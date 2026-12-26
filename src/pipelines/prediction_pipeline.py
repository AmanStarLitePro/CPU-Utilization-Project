import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from src.components.rules_engine import calculate_state_from_hits
from src.pipelines.training_pipeline import training_pipeline
from src.logger_config import setup_logger
import os
import time

log = setup_logger(__name__)

class prediction_pipeline:
    def __init__(self, model_path=None):
        """
        Initializes the Anomaly Predictor.
        
        Args:
            model_path (str): The file path to the saved Prophet Model.
        """
        self.model_path = model_path
        self.loaded_meta_model = training_pipeline.load(self.model_path)

    def detect_anomalies(self, actuals_df, forecasts_df):
        results = pd.merge(
            actuals_df[['ds', 'device_id', 'client_id', 'service_id', 'y']], 
            forecasts_df[['ds', 'device_id', 'yhat', 'yhat_lower', 'yhat_upper']], 
            on=['ds', 'device_id'], 
            how='inner'
        )

        results['yhat_lower'] = results['yhat_lower'].clip(lower=0.0)
        results['yhat_upper'] = results['yhat_upper'].clip(upper=100.0)

        is_anomaly = (results['y'] > results['yhat_upper']) | (results['y'] < results['yhat_lower'])
        
        results['severity_code'] = np.where(is_anomaly, -1, 0)

        return results[['ds', 'device_id', 'severity_code']]
    
    def generate_forecasts(self, df):
        log.info(f"[AI Engine] Loading meta-model from {self.model_path}...")
        try:
            log.info(f"[AI Engine] Generating Prophet predictions for {len(df)} records...")
            forecasts = self.loaded_meta_model.predict(df)
            log.debug(f"[AI Engine] Forecast generation successful. Produced {len(forecasts)} rows.")
            return forecasts
        except Exception as e:
            log.error(f"[AI Engine] Error generating forecasts: {e}", exc_info=True)
            raise e

    def plot_anomalies(self, file_path : str, results_df, device_id=None):
        """
        Plots the actuals, forecasts, and anomalies.
        Real data: Black
        Forecasted data: Blue
        Anomalies: Red
        """
        if device_id is not None:
            df_plot = results_df[results_df['device_id'] == device_id].copy()
        else:
            df_plot = results_df.copy()
            
        df_plot['ds'] = pd.to_datetime(df_plot['ds'])
        df_plot = df_plot.sort_values('ds')
        
        fig = plt.figure(figsize=(14, 7))
        
        plt.plot(df_plot['ds'], df_plot['yhat'], color='blue', label='Forecast', alpha=0.7)
        plt.plot(df_plot['ds'], df_plot['y'], color='black', label='Actual', alpha=0.6)
        
        anomalies = df_plot[df_plot['anomaly'] == True]
        plt.scatter(anomalies['ds'], anomalies['y'], color='red', label='Anomaly', zorder=5, s=60)
        
        title = "Anomaly Detection Results"

        timestamp = pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%d_%H-%M-%S')

        if device_id is not None:
            title += f" for device_id: {device_id}"
            file_name = f"{device_id.replace('.', '_')}_{timestamp}.png"
        else:
            file_name = f"anomaly_plot_all_ips_{timestamp}.png"

        filename = os.path.join(file_path, file_name)

        plt.title(title, fontsize=14, fontweight='bold')
        plt.xlabel("Timeline")
        plt.ylabel("Value")
        plt.legend(loc='upper right')
        plt.grid(True, linestyle=':', alpha=0.6)
        plt.tight_layout()
        
        plt.savefig(filename)
        plt.close(fig)

    def predict_anomalies(self, data, rule_configs=None, hist_states=None):
        log.info("[AI Engine] Starting full anomaly prediction cycle.")
        start_time = time.time()
        
        processed_data = data.copy()

        if 'data_received_on' in processed_data.columns and 'ds' not in processed_data.columns:
            processed_data = processed_data.rename(columns={'data_received_on': 'ds'})
            
        if 'Cpu usage' in processed_data.columns and 'y' not in processed_data.columns:
            processed_data = processed_data.rename(columns={'Cpu usage': 'y'})
        elif 'cpu_usage' in processed_data.columns and 'y' not in processed_data.columns:
            processed_data = processed_data.rename(columns={'cpu_usage': 'y'})

        required_cols = ['ds', 'y', 'device_id', 'client_id', 'service_id']
        for col in required_cols:
            if col not in processed_data.columns:
                processed_data[col] = None

        processed_data = processed_data[required_cols]

        forecasts = self.generate_forecasts(df=processed_data[['ds', 'device_id']])
        evaluated_results = self.detect_anomalies(
            actuals_df=processed_data, 
            forecasts_df=forecasts
        )
        
        log.info(f"[AI Engine] Prediction cycle completed in {time.time() - start_time:.2f} seconds.")
        return evaluated_results