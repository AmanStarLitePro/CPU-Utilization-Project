# src//components/alert_orchestrator.py
import pandas as pd
from typing import Dict, Any, List
from src.components.rules_engine import check_cpu_threshold
from src.pipelines.prediction_pipeline import prediction_pipeline
from src.components.alert_registry import ALARM_FUNCTIONS, STATE_REGISTRY
from src.logger_config import setup_logger

log = setup_logger(__name__)

class AlertOrchestrator:
    def __init__(self, model_path: str):
        self.ai_predictor = prediction_pipeline(model_path=model_path)
        
        self.function_map = {
            "Alarm_Static_CPU": check_cpu_threshold,
            "Alarm_AI_Anomaly": self.ai_predictor.predict_anomalies
        }

    def evaluate_hybrid_alerts(
        self, 
        processed_df: pd.DataFrame, 
        static_cpu_alarm_config: Dict[str, Any] = None, 
        ai_anomaly_alarm_config: Dict[str, Any] = None,
        maintenance_alarms: List[str] = None,
        historical_alarms_df: pd.DataFrame = None
    ) -> pd.DataFrame:
        maintenance_alarms = maintenance_alarms or []
        
        if processed_df is None or processed_df.empty:
            log.warning("[Orchestrator] Input DataFrame is empty. Skipping alert evaluation.")
            return pd.DataFrame()

        required_cols = ["data_received_on", "Cpu usage", "device_id", "client_id", "service_id"]
        for col in required_cols:
            if col not in processed_df.columns:
                processed_df[col] = None

        eval_df = processed_df[required_cols].rename(
            columns={'data_received_on': 'ds', 'Cpu usage': 'y'}
        )
        
        all_alerts = []
        
        config_mapping = {
            "Alarm_Static_CPU": static_cpu_alarm_config or {},
            "Alarm_AI_Anomaly": ai_anomaly_alarm_config or {}
        }
        
        for alarm_name in ALARM_FUNCTIONS:
            func = self.function_map.get(alarm_name)
            if not func: continue
            
            specific_config = config_mapping.get(alarm_name, {})
            
            if alarm_name in maintenance_alarms or specific_config.get('maintenance_mode') is True:
                continue
                
            alarm_df = eval_df.copy()
            
            if 'last_n_minutes' in specific_config:
                cutoff = alarm_df['ds'].max() - pd.Timedelta(minutes=specific_config['last_n_minutes'])
                alarm_df = alarm_df[alarm_df['ds'] >= cutoff]
            elif 'from_date' in specific_config and 'to_date' in specific_config:
                from_dt = pd.to_datetime(specific_config['from_date'], utc=True).tz_localize(None)
                to_dt = pd.to_datetime(specific_config['to_date'], utc=True).tz_localize(None)
                alarm_df = alarm_df[(alarm_df['ds'] >= from_dt) & (alarm_df['ds'] <= to_dt)]

            if alarm_df.empty:
                continue
            
            alarm_df['alarm_name'] = alarm_name
            
            res_df = func(alarm_df, rule_configs=specific_config, hist_states=historical_alarms_df)
            
            chunk = pd.merge(alarm_df, res_df[['ds', 'device_id', 'severity_code']], on=['ds', 'device_id'], how='left')
            chunk['severity_code'] = chunk['severity_code'].fillna(0).astype(int)
            all_alerts.append(chunk)
            
        if not all_alerts:
            return pd.DataFrame()
            
        long_df = pd.concat(all_alerts, ignore_index=True)
        
        anomalies_df = long_df[long_df['severity_code'] != 0].copy()
        normal_df = long_df[long_df['severity_code'] == 0].copy()
        
        if not normal_df.empty:
            normal_df = normal_df.drop_duplicates(subset=['ds', 'device_id']).copy()
            
            if not anomalies_df.empty:
                anomaly_idx = anomalies_df.set_index(['ds', 'device_id']).index
                normal_idx = normal_df.set_index(['ds', 'device_id']).index
                
                normal_df = normal_df[~normal_idx.isin(anomaly_idx)].copy()
                
            normal_df['alarm_name'] = 'System_Baseline'
            
        active_alerts = pd.concat([anomalies_df, normal_df], ignore_index=True)
        
        if active_alerts.empty:
            log.info("[Orchestrator] No readings to process. Skipping database write.")
            return pd.DataFrame()
        
        active_alerts['severity'] = active_alerts['severity_code'].map(STATE_REGISTRY).fillna("critical")
        final_alerts = active_alerts.rename(columns={'ds': 'timestamp', 'y': 'cpu_usage'})
        
        final_alerts = final_alerts.sort_values('timestamp').reset_index(drop=True)
        
        return final_alerts[['timestamp', 'device_id', 'client_id', 'service_id', 'cpu_usage', 'alarm_name', 'severity']]