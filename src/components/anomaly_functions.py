import os
import sys
import pandas as pd
from typing import List, Dict, Any, Optional
from cassandra.cluster import Session
from cassandra.concurrent import execute_concurrent_with_args
from cassandra.query import SimpleStatement, ConsistencyLevel
from fastapi import HTTPException, params
from dateutil import parser
from datetime import timezone
from dotenv import load_dotenv
import time
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np


current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, "../../.."))
sys.path.append(project_root)

from src.pipelines.training_pipeline import training_pipeline
from src.utils.cassandra_utils import fetch_cassandra_data
from src.pipelines.data_pipeline import data_pipeline
from src.logger_config import setup_logger
from src.components.alert_orchestrator import AlertOrchestrator
from src.utils.cassandra_utils import get_user_configuration_from_db

import json
from pathlib import Path

load_dotenv()

log = setup_logger(__name__)

STATE_FILE = "artifacts/alert_state_tracking/last_processed_state.json"
KEYSPACE_NAME = os.getenv("CASSANDRA_KEYSPACE")
model_file_path = os.path.join("artifacts", "generic_anomaly_model", "prophet_model.joblib")
GLOBAL_ORCHESTRATOR = AlertOrchestrator(model_path=model_file_path)

def update_last_timestamp(timestamp: str, service_id: str, repeat_count: int = 0):
    """
    Persists the most recent data timestamp and a repeat_count to the local JSON state file.
    Used to maintain continuity and detect stale data streams across processing cycles.
    """
    state_path = Path(STATE_FILE)
    data = {}
    try:
        if not state_path.parent.exists():
            state_path.parent.mkdir(parents=True, exist_ok=True)

        if state_path.exists() and state_path.stat().st_size > 0:
            with open(STATE_FILE, "r") as f:
                data = json.load(f)
        
        if service_id not in data:
            data[service_id] = {}
            
        data[service_id]["timestamp"] = timestamp
        data[service_id]["repeat_count"] = repeat_count
        
        with open(STATE_FILE, "w") as f:
            json.dump(data, f, indent=4)
            
    except Exception as e:
        log.error(f"[State Tracker] Failed to update state file {STATE_FILE}: {e}")

def plot_static_anomaly_data(api_response: dict, output_dir: str = "artifacts/anomaly_plots"):
    """
    Parses Cassandra/FastAPI JSON payload and generates a static 
    Seaborn/Matplotlib PNG visualization showing CPU usage and anomalies
    for EACH unique device_id in the dataset.
    """
    records = api_response.get("data", [])
    if not records:
        log.warning("No data records found to plot.")
        return []

    os.makedirs(output_dir, exist_ok=True)

    df = pd.DataFrame(records)
    
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    df = df.sort_values('timestamp')
    
    if 'device_id' not in df.columns:
        df['device_id'] = 'Unknown_Device'

    unique_devices = df['device_id'].unique()
    saved_file_paths = []

    for device_id in unique_devices:
        
        device_df = df[df['device_id'] == device_id]
        
        if device_df.empty:
            continue
            
        fig = plt.figure(figsize=(14, 7))
        
        sns.lineplot(
            data=device_df, 
            x='timestamp', 
            y='cpu_usage', 
            color='blue', 
            label='CPU Usage Baseline', 
            linewidth=1.5,
            alpha=0.7
        )
        
        # anomalies = device_df[device_df['anomaly'] == True]
        # if not anomalies.empty:
        #     sns.scatterplot(
        #         data=anomalies, 
        #         x='timestamp', 
        #         y='cpu_usage', 
        #         color='red', 
        #         s=80, 
        #         label='Anomaly Detected', 
        #         zorder=5 
        #     )

        anomalies = device_df[device_df['severity'] != 'normal']
        
        if not anomalies.empty:
            sns.scatterplot(
                data=anomalies, 
                x='timestamp', 
                y='cpu_usage', 
                color='red', 
                s=80, 
                label='Alert Detected', 
                zorder=5 
            )

        plt.title(f" CPU Utilization & Anomalies\nDevice ID: {device_id}", fontsize=14, fontweight='bold')
        plt.xlabel("Timestamp")
        plt.ylabel("CPU Usage (%)")
        plt.ylim(0, 100)  
        plt.legend(loc='upper right')
        plt.grid(True, linestyle=':', alpha=0.6)
        plt.xticks(rotation=30)
        plt.tight_layout()

        timestamp_str = pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%d_%H-%M-%S')
        clean_device_id = str(device_id).replace('.', '_').replace('-', '_')
        file_name = f"cpu_anomaly_{clean_device_id}_{timestamp_str}.png"
        file_path = os.path.join(output_dir, file_name)

        plt.savefig(file_path, dpi=300)
        plt.close(fig) 
        
        saved_file_paths.append(file_path)
        log.info(f"Static anomaly plot successfully generated for device {device_id} at: {file_path}")

    return saved_file_paths

def plot_drift_analysis(historical_df: pd.DataFrame, current_df: pd.DataFrame, device_id: str, output_dir: str = "artifacts/drift_plots"):
    """
    Plots historical training distribution vs current live readings for a device 
    and saves the output image directly to disk.
    """
    hist_device = historical_df[historical_df['device_id'] == device_id]
    curr_device = current_df[current_df['device_id'] == device_id]
    
    if hist_device.empty or curr_device.empty:
        log.warning(f"Insufficient data to generate drift plot for device_id: {device_id}")
        return None

    os.makedirs(output_dir, exist_ok=True)

    fig = plt.figure(figsize=(12, 5))
    
    sns.kdeplot(hist_device['Cpu usage'], color='gray', fill=True, label='Training Distribution Baseline')
    
    latest_live_cpu = curr_device['Cpu usage'].values[-1]
    plt.axvline(latest_live_cpu, color='red', linestyle='--', linewidth=2, label=f'Current Live CPU ({latest_live_cpu:.2f}%)')
    
    plt.title(f"Data Drift Analysis for Device: {device_id}", fontsize=12, fontweight='bold')
    plt.xlabel("CPU Usage %")
    plt.ylabel("Density")
    plt.legend(loc='upper right')
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    
    timestamp = pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%d_%H-%M-%S')
    clean_device_id = str(device_id).replace('.', '_').replace('-', '_')
    file_name = f"drift_{clean_device_id}_{timestamp}.png"
    file_path = os.path.join(output_dir, file_name)
    
    plt.savefig(file_path, dpi=300)
    plt.close(fig)
    
    log.info(f"Saved data drift plot for device {device_id} to {file_path}")
    return file_path

def generate_dynamic_description(alarm_name: str, row: dict) -> str:
    """
    Generates a context-aware description string by injecting actual metric values
    and matched user configuration thresholds into the conditionals.
    """
    def fmt(val, unit=""):
        try:
            if val is not None and not pd.isna(val):
                return f"{round(float(val), 2)}{unit}"
        except (ValueError, TypeError):
            pass
        return "N/A"

    user_config = row.get('user_configuration') or {}
    
    if alarm_name == "Alarm_Static_CPU":
        static_config = user_config.get("static_cpu_alarm_config", {})
        thresh = static_config.get('cpu_threshold', 85.0)
        cpu_usage = fmt(row.get('cpu_usage'), '%')
        thresh_fmt = fmt(thresh, '%')
        return f"CPU usage ({cpu_usage}) exceeded the ({thresh_fmt}) threshold"

    elif alarm_name == "Alarm_AI_Anomaly":
        cpu_usage = fmt(row.get('cpu_usage'), '%')
        return f"AI Alert: CPU usage ({cpu_usage}) deviated from expected behavioral baseline"

    return "Alarm logic condition met."

def attach_user_configurations(records: List[Dict], params: Dict[str, Any], session: Session) -> List[Dict]:
    """
    Fetches user configurations directly from native Cassandra table 
    and matches them to records based on service_id and device_id.
    """
    if not records:
        return records

    try:
        service_id = params.get('service_id')
        db_configs = get_user_configuration_from_db(session, service_id)
        
        config_map = {cfg['device_id']: cfg for cfg in db_configs}
        default_config = config_map.get('DEFAULT', {})

        for rec in records:
            rec_dev = str(rec.get('device_id', ''))
            matched_config = config_map.get(rec_dev, default_config)

            rec['user_configuration'] = matched_config
            rec['description'] = generate_dynamic_description(rec.get('alarm_name'), rec)

        return records

    except Exception as e:
        log.error(f"[Alert System] Failed to attach user configurations from DB: {e}")
        return records
       
def anomaly_detection(
    service_id: str,
    device_id: str = None, 
    static_cpu_alarm_config: dict = None, 
    ai_anomaly_alarm_config: dict = None, 
    maintenance_alarms: List[str] = None, 
    historical_alarms_df: pd.DataFrame = None,
    session: Session = None
):
    log.info("[Pipeline] --- Fetching Historical Context Data from Cassandra ---")
    try:
        now_utc = pd.Timestamp.now(tz='UTC')
        all_configs = [static_cpu_alarm_config, ai_anomaly_alarm_config]
        
        conf_from = None
        conf_to = None

        for conf in all_configs:
            if conf and isinstance(conf, dict):
                if 'from_date' in conf and 'to_date' in conf:
                    dt_from = pd.to_datetime(conf['from_date'], utc=True)
                    dt_to = pd.to_datetime(conf['to_date'], utc=True)
                    conf_from = min(conf_from, dt_from) if conf_from else dt_from
                    conf_to = max(conf_to, dt_to) if conf_to else dt_to
                elif 'last_n_minutes' in conf:
                    dt_from = now_utc - pd.Timedelta(minutes=conf['last_n_minutes'])
                    conf_from = min(conf_from, dt_from) if conf_from else dt_from
                    conf_to = max(conf_to, now_utc) if conf_to else now_utc

        earliest_from = conf_from if conf_from else (now_utc - pd.Timedelta(minutes=10))
        latest_to = conf_to if conf_to else now_utc

        from_date_str = earliest_from.strftime('%Y-%m-%dT%H:%M:%S')
        to_date_str = latest_to.strftime('%Y-%m-%dT%H:%M:%S')

        raw_data = fetch_cassandra_data(
            service_id=service_id, 
            device_id=device_id or "", 
            from_date=from_date_str, 
            to_date=to_date_str,
            session=session
        )
        
    except Exception as e:
            log.error(f"[Pipeline] Exception Raised on data fetching: {e}", exc_info=True)
            return pd.DataFrame(), []

    if not raw_data:
        log.warning(f"[Pipeline] No data retrieved in the last 10 minutes window.")
        processed_df = pd.DataFrame(columns=["data_received_on", "Cpu usage", "device_id", "client_id", "service_id"])
        latest_pull_ts = str(pd.Timestamp.now(tz='UTC'))
    else:
        latest_pull_ts = max([r.get('data_received_on') for r in raw_data if r.get('data_received_on')])
    
    state_data = {}
    if Path(STATE_FILE).exists():
        with open(STATE_FILE, "r") as f:
            try:
                state_data = json.load(f).get(service_id, {"timestamp": None, "repeat_count": 0})
            except json.JSONDecodeError:
                pass
                
    last_ts = state_data.get("timestamp")
    repeat_count = state_data.get("repeat_count", 0)

    if str(latest_pull_ts) == str(last_ts):
        repeat_count += 1
        log.info(f"[Pipeline] Stale data alert for {service_id}. Count: {repeat_count}")
        if repeat_count >= 2:
            update_last_timestamp(timestamp=str(latest_pull_ts), service_id=service_id, repeat_count=repeat_count)
            log.info("[Pipeline] Skipping evaluation: Stale data threshold reached.")
            return pd.DataFrame(), []
    else:
        repeat_count = 0
        
    update_last_timestamp(timestamp=str(latest_pull_ts), service_id=service_id, repeat_count=repeat_count)

    if historical_alarms_df is not None and not historical_alarms_df.empty and raw_data:
        try:
            latest_hist_ts = pd.to_datetime(historical_alarms_df['timestamp'].max(), utc=True)
            earliest_raw_ts = pd.to_datetime(
                min([r.get('data_received_on') for r in raw_data if r.get('data_received_on')]), 
                utc=True
            )
            
            time_gap = earliest_raw_ts - latest_hist_ts
            
            if time_gap > pd.Timedelta(minutes=30):
                log.warning(
                    f"[Pipeline] Stale historical state detected for {service_id}! "
                    f"Time gap was {time_gap}. Resetting historical hits."
                )
                historical_alarms_df = pd.DataFrame()
        except Exception as e:
            log.warning(f"[Pipeline] Error checking historical time gap: {e}")

    log.info("[Pipeline] --- Processing Raw Data ---")
    if raw_data:
        processed_df = data_pipeline().data_processing(raw_data)
    
    final_alerts_df = GLOBAL_ORCHESTRATOR.evaluate_hybrid_alerts(
        processed_df, 
        static_cpu_alarm_config=static_cpu_alarm_config,
        ai_anomaly_alarm_config=ai_anomaly_alarm_config,
        maintenance_alarms=maintenance_alarms, 
        historical_alarms_df=historical_alarms_df
    )
    
    offline_devices_list = []
    if historical_alarms_df is not None and not historical_alarms_df.empty:
        active_devices = processed_df['device_id'].unique() if not processed_df.empty else []
        offline_devices = set(historical_alarms_df['device_id']) - set(active_devices)
        offline_devices_list = list(offline_devices)
    
    return final_alerts_df, offline_devices_list

def store_data(data_chunk: List[Dict], session: Session, service_id: str,) -> int:
    if not data_chunk: return 0

    clean_service_id = service_id.replace('-', '').lower()
    table_name = f"alerts_{clean_service_id}"

    CREATE_BASE_CQL = """
    CREATE TABLE IF NOT EXISTS {keyspace}."{table_name}" ( 
        timestamp timestamp,
        device_id text,
        client_id text, 
        service_id text, 
        cpu_usage double,
        alarm_name text,
        severity text,
        acknowledged boolean,
        PRIMARY KEY ((service_id, device_id), timestamp, alarm_name)
    ) WITH CLUSTERING ORDER BY (timestamp DESC, alarm_name ASC);
    """

    INSERT_BASE_CQL = """
    INSERT INTO {keyspace}."{table_name}" 
    (timestamp, device_id, client_id, service_id, cpu_usage, alarm_name, severity, acknowledged)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    
    try:
        session.execute(CREATE_BASE_CQL.format(keyspace=KEYSPACE_NAME, table_name=table_name))
        stmt = session.prepare(INSERT_BASE_CQL.format(keyspace=KEYSPACE_NAME, table_name=table_name))

        params_list = []
        for record in data_chunk:
            ts_obj = parser.parse(str(record.get('timestamp')))
            if ts_obj.tzinfo is None: ts_obj = ts_obj.replace(tzinfo=timezone.utc)

            data_tuple = (
                ts_obj,                                    
                str(record.get('device_id')),              
                str(record.get('client_id')),              
                str(record.get('service_id', service_id)),             
                float(record.get('cpu_usage', 0.0)),
                str(record.get('alarm_name')),
                str(record.get('severity', 'normal')),
                False
            )
            params_list.append(data_tuple)

        results = execute_concurrent_with_args(session, stmt, params_list, concurrency=50)
        return sum(1 for success, result in results if success)

    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Cassandra insert error: {e}")

def save_data_to_cassandra(
    session: Session,
    service_id: str,
    device_id: str = None,
    static_cpu_alarm_config: dict = None, 
    ai_anomaly_alarm_config: dict = None, 
    maintenance_alarms: List[str] = None
):
    start_time = time.time()

    try:
        log.info(f"Starting anomaly evaluation for service: {service_id}")
        
        static_cpu_alarm_config = static_cpu_alarm_config or {}
        ai_anomaly_alarm_config = ai_anomaly_alarm_config or {}
        maintenance_alarms = maintenance_alarms or []

        max_rows_needed = max(
            static_cpu_alarm_config.get('warning_hits', 1), 
            ai_anomaly_alarm_config.get('critical_hits', 3)
        )
        
        historical_alarms_df = pd.DataFrame()
        try:
            clean_service_id = service_id.replace('-', '').lower()
            table_name = f"alerts_{clean_service_id}"
            
            row_limit = max_rows_needed * 2 * 50 
            
            query = f"""SELECT "timestamp", device_id, alarm_name, severity 
                        FROM {KEYSPACE_NAME}."{table_name}" 
                        WHERE service_id = %s
                        LIMIT %s ALLOW FILTERING"""
            
            hist_rows = session.execute(query, (service_id, row_limit))
            
            hist_dict = {}
            state_to_id_map = {"normal": 0, "warning": 1, "critical": -1}
            
            for row in hist_rows:
                r = dict(row._asdict())
                ts = r['timestamp']
                dev = r['device_id']
                
                key = (ts, dev)
                
                if key not in hist_dict:
                    hist_dict[key] = {'timestamp': ts, 'device_id': dev}
                
                severity_str = str(r.get('severity', 'normal')).lower()
                hist_dict[key][r['alarm_name']] = state_to_id_map.get(severity_str, 0)
                
            if hist_dict:
                historical_alarms_df = pd.DataFrame(list(hist_dict.values()))
                historical_alarms_df['timestamp'] = pd.to_datetime(historical_alarms_df['timestamp'])
                historical_alarms_df = historical_alarms_df.sort_values('timestamp', ascending=False).reset_index(drop=True)
                
                log.info(f"[Pipeline] Successfully fetched and pivoted {len(historical_alarms_df)} historical records for context.")

        except Exception as e:
            log.warning(f"[Pipeline] Could not fetch historical states: {e}")
        
        anomalies_df, offline_devices = anomaly_detection(
            static_cpu_alarm_config=static_cpu_alarm_config,
            ai_anomaly_alarm_config=ai_anomaly_alarm_config,
            maintenance_alarms=maintenance_alarms,
            service_id=service_id,
            device_id=device_id,
            historical_alarms_df=historical_alarms_df,
            session=session
        )

        if anomalies_df is None or anomalies_df.empty:
            return {
                "status": "SUCCESS",
                "total_records_inserted": 0,
                "duration_seconds": round(time.time() - start_time, 3),
                "message": "Alert evaluation returned no data.",
                "offline_devices": offline_devices
            }

        data_to_save = anomalies_df.to_dict(orient='records')
        
        if session is None:
            raise HTTPException(status_code=503, detail="Cassandra session is not initialized or available.")

        inserted_count = store_data(
            data_chunk=data_to_save, 
            service_id=service_id, 
            session=session
        )
        
        duration = time.time() - start_time
        
        return {
            "status": "SUCCESS",
            "total_records_inserted": inserted_count,
            "duration_seconds": round(duration, 3),
            "message": f"Batch ingestion completed successfully for service id : {service_id}.",
            "offline_devices": offline_devices
        }
    
    except HTTPException:
        raise
    except Exception as e:
        log.error(f"An unexpected error occurred during batch execution: {e}")
        raise HTTPException(status_code=500, detail=f"An unexpected error occurred during batch execution: {e}")
    
def fetch_data_from_cassandra(session: Session, params: Dict[str, Any] = None) -> List[Dict]:
    """
    Constructs and executes a CQL query against the unified alerts Cassandra table,
    then attaches dynamic user configurations and descriptions to each record.
    """
    service_id = params.get('service_id') if params else None

    if params is None:
        params = {}
        
    if not service_id:
        raise HTTPException(status_code=400, detail="Missing required parameter: 'service_id'.")
        
    limit = params.get('limit', 1000)
    
    if not KEYSPACE_NAME:
        raise HTTPException(status_code=500, detail="Cassandra keyspace is not configured.")

    clean_service_id = service_id.replace("-", "").lower()
    table_name = f"alerts_{clean_service_id}"

    where_clauses = ["service_id = %s"]
    query_values = [service_id]
    
    if params.get('device_id'): 
        where_clauses.append("device_id = %s")
        query_values.append(params['device_id'])
    if params.get('client_id'): 
        where_clauses.append("client_id = %s")
        query_values.append(params['client_id'])
    if params.get('severity'): 
        severities = params['severity']
        if isinstance(severities, str): severities = [severities]
        sev_str = ", ".join([f"'{s}'" for s in severities])
        where_clauses.append(f"severity IN ({sev_str})")
    if params.get('from_date'): 
        where_clauses.append(f"timestamp >= %s")
        query_values.append(params['from_date'])
    if params.get('to_date'): 
        where_clauses.append(f"timestamp <= %s")
        query_values.append(params['to_date'])
    
    where_clause = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    cql_query = f"""
        SELECT timestamp, device_id, client_id, service_id, cpu_usage, alarm_name, severity, acknowledged
        FROM {KEYSPACE_NAME}."{table_name}"
        {where_clause}
        LIMIT %s ALLOW FILTERING;
    """
    
    query_values.append(limit)

    results_list = []
    
    try:
        if session is None:
            raise HTTPException(status_code=503, detail="Cassandra session is not initialized or available.")
             
        statement = SimpleStatement(cql_query, consistency_level=ConsistencyLevel.LOCAL_QUORUM)
        rows = session.execute(statement, query_values, timeout=30.0)
        
        for row in rows:
            timestamp_dt = row.timestamp
            formatted_timestamp = None
            
            if timestamp_dt is not None:
                if hasattr(timestamp_dt, 'tzinfo') and timestamp_dt.tzinfo is None:
                    timestamp_dt = timestamp_dt.replace(tzinfo=timezone.utc)
                formatted_timestamp = timestamp_dt.strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + "Z"
            
            results_list.append({
                "timestamp": formatted_timestamp, 
                "device_id": row.device_id,
                "client_id": row.client_id,
                "service_id": row.service_id,
                "alarm_name": getattr(row, 'alarm_name', 'Alarm_Static_CPU'),
                "cpu_usage": row.cpu_usage,
                "severity": row.severity,
                "acknowledged": row.acknowledged
            })

    except Exception as e:
        log.error(f"Cassandra query failed for table {table_name} with query: {cql_query}. Error: {e}")
        raise HTTPException(status_code=500, detail=f"Cassandra query failed for table {table_name}: {e}")
        
    results_list.sort(key=lambda x: x['timestamp'] if x['timestamp'] else "")
    
    params_context = {
        'ticket': params.get('ticket'),
        'ticket_type': params.get('ticket_type'),
        'account_id': params.get('account_id'),
        'software_id': params.get('software_id'),
        'service_id': params.get('service_id'),
        'device_id': params.get('device_id'),
        'client_id': params.get('client_id')
    }
    results_list = attach_user_configurations(results_list, params_context, session=session)
        
    return results_list

def fetch_latest_alarm_states_from_cassandra(params: Dict[str, Any], session: Session) -> List[Dict]:
    service_id = params.get('service_id')
    clean_service_id = service_id.replace("-", "").lower()
    table_name = f"alerts_{clean_service_id}"

    where_clauses = ["service_id = %s"]
    query_values = [service_id]

    if params.get('device_id'): 
            where_clauses.append("device_id = %s")
            query_values.append(params['device_id'])
    if params.get('from_date'): 
        where_clauses.append(f"timestamp >= %s")
        query_values.append(params['from_date'])
    if params.get('to_date'): 
        where_clauses.append(f"timestamp <= %s")
        query_values.append(params['to_date'])

    where_clauses.append(f"Acknowledged = false")
    
    where_clause = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    cql_query = f'SELECT * FROM {KEYSPACE_NAME}."{table_name}" {where_clause} ALLOW FILTERING;'

    try:
        stmt = SimpleStatement(cql_query, consistency_level=ConsistencyLevel.LOCAL_QUORUM)
        rows = session.execute(stmt, query_values, timeout=30.0)
        
        all_rows = [dict(r._asdict()) for r in rows]
        all_rows.sort(key=lambda x: x['timestamp'], reverse=True)

        target_states = [s.lower() for s in params.get('severity', [])] if params.get('severity') else []
        requested_alarms = params.get('alarm_names', [])

        latest_results = []
        seen_alarms = set()
        
        for raw_dict in all_rows:
            device = raw_dict.get('device_id')
            alarm_name = raw_dict.get('alarm_name')
            state_val = str(raw_dict.get('severity', '')).lower()
            
            alarm_key = (device, alarm_name)
            
            if alarm_key not in seen_alarms:
                seen_alarms.add(alarm_key) 
                
                if (not requested_alarms or alarm_name in requested_alarms) and \
                   (not target_states or state_val in target_states):
                    
                    ts_val = raw_dict.get('timestamp')
                    if ts_val and ts_val.tzinfo is None:
                        ts_val = ts_val.replace(tzinfo=timezone.utc)
                    raw_dict['timestamp'] = ts_val.strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + "Z" if ts_val else None
                    
                    raw_dict['description'] = generate_dynamic_description(alarm_name, raw_dict)
                    latest_results.append(raw_dict)

        if params.get('include_trends') and latest_results:
            for record in latest_results:
                record_ts = pd.to_datetime(record['timestamp'], utc=True)
                window_start = record_ts - pd.Timedelta(minutes=30)
                
                trend_data = [r['cpu_usage'] for r in all_rows 
                              if r['device_id'] == record['device_id'] 
                              and r['alarm_name'] == record['alarm_name']
                              and window_start <= pd.to_datetime(r['timestamp'], utc=True) <= record_ts]
                
                record['trends'] = {"data": trend_data[::-1]} # reverse to chronological

        params_context = {
                'ticket': params.get('ticket'),
                'ticket_type': params.get('ticket_type'),
                'account_id': params.get('account_id'),
                'software_id': params.get('software_id'),
                'service_id': params.get('service_id'),
                'device_id': params.get('device_id'),
                'client_id': params.get('client_id')
            }

        latest_results = attach_user_configurations(latest_results, params_context, session=session)

        return latest_results

    except Exception as e:
        log.error(f"Failed to fetch latest states: {e}")
        raise HTTPException(status_code=500, detail=str(e))

def count_latest_alarms_from_db(params: Dict[str, Any], session: Session) -> Dict[str, Any]:
    records = fetch_latest_alarm_states_from_cassandra(params, session)
    requested_alarms = params.get('alarm_names', ["Alarm_Static_CPU", "Alarm_AI_Anomaly"])
    input_states = params.get('severity', ['warning', 'critical', 'ai_alert'])

    if isinstance(input_states, str): input_states = [input_states]

    final_counts = {}
    df = pd.DataFrame(records)
    
    for state_str in input_states:
        state_key = state_str.lower()
        state_dict = {}
        for alarm in requested_alarms:
            if not df.empty and 'alarm_name' in df.columns and 'severity' in df.columns:
                count = ((df['alarm_name'] == alarm) & (df['severity'].astype(str).str.lower() == state_key)).sum()
                state_dict[alarm] = int(count)
            else:
                state_dict[alarm] = 0
        final_counts[state_key] = state_dict
            
    return final_counts

def test_alert_logic(
    records: List[Dict[str, Any]], 
    static_cpu_alarm_config: dict = None,
    ai_anomaly_alarm_config: dict = None,
    maintenance_alarms: List[str] = None
) -> List[Dict[str, Any]]:
    """Manual testing utility bypassing database fetch."""
    log.info(f"Executing manual test for alarm logic with {len(records)} records.")
    
    df_processed = data_pipeline().data_processing(records)
    if df_processed.empty: return []

    df_alarms = GLOBAL_ORCHESTRATOR.evaluate_hybrid_alerts(
        df_processed, 
        static_cpu_alarm_config=static_cpu_alarm_config,
        ai_anomaly_alarm_config=ai_anomaly_alarm_config, 
        maintenance_alarms=maintenance_alarms
    )

    df_alarms = df_alarms.replace([np.inf, -np.inf], None)
    df_alarms = df_alarms.astype(object).where(pd.notnull(df_alarms), None)
    
    return df_alarms.to_dict(orient='records')

def fetch_metrics_with_anomaly_flag(
    session: Session,
    service_id: str,
    from_date: str,
    to_date: str,
    device_id: str = None,
    alarm_name: str = None
) -> List[Dict[str, Any]]:
    clean_service_id = service_id.replace("-", "").lower()
    table_name = f"alerts_{clean_service_id}"

    where_clauses = ["service_id = %s", "timestamp >= %s", "timestamp <= %s"]
    query_params = [service_id, from_date, to_date]

    if device_id:
        where_clauses.append("device_id = %s")
        query_params.append(device_id)

    if alarm_name:
        where_clauses.append("alarm_name = %s")
        query_params.append(alarm_name)
    else:
        where_clauses.append("alarm_name IN ('System_Baseline', 'Alarm_AI_Anomaly')")

    where_stmt = " WHERE " + " AND ".join(where_clauses)
    cql_query = f"""
        SELECT timestamp, device_id, client_id, service_id, cpu_usage, alarm_name, severity, acknowledged
        FROM {KEYSPACE_NAME}."{table_name}"
        {where_stmt}
        ALLOW FILTERING;
    """

    results_dict = {}
    try:
        stmt = SimpleStatement(cql_query, consistency_level=ConsistencyLevel.LOCAL_QUORUM)
        rows = session.execute(stmt, query_params, timeout=30.0)
        
        for row in rows:
            r_alarm = str(getattr(row, 'alarm_name', ''))
            
            if alarm_name and r_alarm != alarm_name:
                continue
                
            is_anomaly = str(getattr(row, 'severity', 'normal')).lower() != 'normal'
            
            ts = row.timestamp
            if ts:
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                ts_str = ts.strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + "Z"
            else:
                continue

            dev_id = str(getattr(row, 'device_id', ''))
            
            record = {
                "service_id": str(getattr(row, 'service_id', service_id)),
                "device_id": dev_id,
                "client_id": str(getattr(row, 'client_id', '')),
                "timestamp": ts_str,
                "cpu_usage": round(float(getattr(row, 'cpu_usage', 0.0)), 2),
                "alarm_name": r_alarm,
                "acknowledged": bool(getattr(row, 'acknowledged', False)),
                "anomaly": is_anomaly
            }
            
            key = (dev_id, ts_str)
            
            if key not in results_dict:
                results_dict[key] = record
            elif r_alarm != 'System_Baseline':
                results_dict[key] = record
            
    except Exception as e:
        log.warning(f"[Graph Analysis] Failed to query alert table {table_name}: {e}")

    result_records = list(results_dict.values())
    result_records.sort(key=lambda x: x['timestamp'] if x['timestamp'] else "")
    
    return result_records

def update_alarm_flags_in_db(params: Dict[str, Any], session: Session) -> Dict[str, Any]:
    """
    Updates the acknowledged flag for a specific alarm incident.
    Searches backwards and updates the entire continuous active streak of that specific alarm incident.
    """
    log.info(f"[Alert System] Updating flags and resolving streaks for {params.get('device_id')} at {params.get('timestamp')}")

    alarm_name = params.get('alarm_name')
    timestamp = params.get('timestamp')
    acknowledged_val = params.get('acknowledged')
    
    service_id = params.get('service_id')
    device_id = params.get('device_id')
    
    if not service_id:
        raise ValueError("service_id is required.")
        
    clean_service_id = service_id.replace('-', '').lower()
    table_name = f"alerts_{clean_service_id}"
    
    target_ts = pd.to_datetime(timestamp, utc=True).replace(tzinfo=None)
    
    search_ts = (target_ts + pd.Timedelta(seconds=1)).to_pydatetime()
        
    streak_query = f"""
        SELECT timestamp, severity FROM {KEYSPACE_NAME}."{table_name}"
        WHERE service_id = %s AND device_id = %s AND timestamp <= %s AND alarm_name = %s
        ALLOW FILTERING
    """
    
    try:
        rows = session.execute(streak_query, (service_id, device_id, search_ts, alarm_name))
        
        timestamps_to_update = []
        for row in rows:
            severity_str = str(row.severity).lower()
            if severity_str == 'normal':
                break
            timestamps_to_update.append(row.timestamp)
            
        if not timestamps_to_update:
            return {"status": "SKIPPED", "message": "No matching active alarm records found to update."}

        updates = []
        if acknowledged_val is not None:
            updates.append("acknowledged = ?")
            
        if not updates:
            return {"status": "SKIPPED", "message": "No valid flags provided."}
            
        update_query = f"""
            UPDATE {KEYSPACE_NAME}."{table_name}"
            SET {', '.join(updates)}
            WHERE service_id = ? AND device_id = ? AND timestamp = ? AND alarm_name = ?
        """
        update_stmt = session.prepare(update_query)
        
        params_list = []
        for ts in timestamps_to_update:
            values = []
            if acknowledged_val is not None:
                is_ack = str(acknowledged_val).lower() in ['true', '1', 't', 'y', 'yes']
                values.append(is_ack)
                
            values.extend([service_id, device_id, ts, alarm_name])
            params_list.append(tuple(values))

        rows_affected = 0
        if params_list:
            from cassandra.concurrent import execute_concurrent_with_args
            results = execute_concurrent_with_args(session, update_stmt, params_list, concurrency=50)
            for success, _ in results:
                if success:
                    rows_affected += 1

        log.info(f"[Alert System] Successfully updated flags for {rows_affected} continuous records.")
        return {
            "status": "SUCCESS", 
            "message": f"Alarm flags updated successfully across {rows_affected} consecutive records."
        }
        
    except Exception as e:
        log.error(f"[Alert System] Failed to execute Cassandra streak UPDATE: {e}")
        raise RuntimeError(f"Database update failed: {e}")
    
def train_model(session: Session, days_training: int = 45):
    log.info("--- Fetching Data from Cassandra ---")

    from_date = (pd.Timestamp.now(tz='UTC') - pd.Timedelta(days=days_training)).strftime('%Y-%m-%d %H:%M:%S.%f%z')
    to_date = pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%d %H:%M:%S.%f%z')

    data = fetch_cassandra_data(from_date=from_date, to_date=to_date, session=session)

    dp = data_pipeline(standard_date_column='data_received_on')
    processed_data = dp.data_processing(data)

    log.info("\n--- Initializing Training Pipeline ---")
    trainer = training_pipeline(model_path=os.path.join("artifacts", "generic_anomaly_model", "prophet_model.joblib"))
    
    log.info("\n--- Training Prophet Models ---")
    trainer.train_model(data=processed_data) 
    log.info("\n--- All Model Training Completed Successfully ---")

    GLOBAL_ORCHESTRATOR.ai_predictor.loaded_meta_model = training_pipeline.load(
        os.path.join("artifacts", "generic_anomaly_model", "prophet_model.joblib")
    )
    log.info("--- Global model successfully updated in memory ---")