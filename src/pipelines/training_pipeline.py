import os
import sys

current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, "../../.."))
sys.path.append(project_root)

import pandas as pd
from prophet import Prophet
import joblib
from prophet.diagnostics import cross_validation, performance_metrics
from src.utils.cassandra_utils import fetch_cassandra_data
from src.pipelines.data_pipeline import data_pipeline
from joblib import Parallel, delayed
import itertools
import numpy as np
from src.logger_config import setup_logger

log = setup_logger(__name__)

class training_pipeline:
    def __init__(self, model_path, best_params_dict=None):
        """
        best_params_dict: A dictionary mapping IPs to their best parameters.
                          If None, default Prophet parameters are used.
        """
        self.models = {}
        self.meta_data = {}
        self.best_params_dict = best_params_dict or {}
        self.model_path = model_path

    def fit(self, df):
        """
        Groups data by device_id and trains a model for each.
        Expects df to have columns: ['ds', 'y', 'device_id']
        """
        device_list = df['device_id'].unique()

        log.debug(f"list of unique devices found in data : {device_list}")
        
        for device_id in device_list:
            ip_data = df[df['device_id'] == device_id][['ds', 'y']].copy()
            
            params = self.best_params_dict.get(device_id, {})
            
            m = Prophet(**params)
            m.fit(ip_data)
            
            self.models[device_id] = m
            self.meta_data[device_id] = {
                "training_points": len(ip_data),
                "min_date": ip_data['ds'].min(),
                "max_date": ip_data['ds'].max(),
                "params": params
            }
            log.info(f"Trained model for device_id: {device_id} with {len(ip_data)} data points.")
            
    def predict(self, future_df):
        """
        Generates predictions.
        Expects future_df to have columns: ['ds', 'device_id']
        """
        results = []
        ips = future_df['device_id'].unique()
        
        for device_id in ips:
            if device_id not in self.models:
                log.warning(f"No trained model found for device_id {device_id}. Skipping.")
                continue
                
            device_df = future_df[future_df['device_id'] == device_id][['ds']]
            
            forecast = self.models[device_id].predict(device_df)
            
            forecast['device_id'] = device_id
            results.append(forecast)
            
        if not results:
            raise ValueError("No predictions were generated.")
            
        return pd.concat(results, ignore_index=True)
    
    def plot(self, forecast, device_id=None):
        """
        Plots the forecast for a given device_id. If no device_id is provided, it plots the first one found.
        """
        if device_id is None:
            device_id = forecast['device_id'].iloc[0]
            
        if device_id not in self.models:
            raise ValueError(f"No trained model found for device_id {device_id}.")
            
        ip_forecast = forecast[forecast['device_id'] == device_id]
        return self.models[device_id].plot(ip_forecast)

    def plot_components(self, forecast, device_id=None):
        """
        Plots the forecast components for a given device_id.
        """
        if device_id is None:
            device_id = forecast['device_id'].iloc[0]
            
        if device_id not in self.models:
            raise ValueError(f"No trained model found for device_id {device_id}.")
            
        ip_forecast = forecast[forecast['device_id'] == device_id]
        return self.models[device_id].plot_components(ip_forecast)

    def evaluate_params(self, params, data):
        """Helper function to train and score a single parameter set"""
        try:
            tuning_data = data.resample('1H', on='ds').mean().dropna().reset_index()
            if len(tuning_data) < 20:
                tuning_data = data
                
            m = Prophet(**params)
            m.fit(tuning_data)
            
            df_cv = cross_validation(
                m, 
                initial='10 days', 
                period='5 days', 
                horizon='1 day', 
                parallel=None
            )
            df_p = performance_metrics(df_cv, metrics=['rmse'])
            return df_p['rmse'].mean()
        except Exception as e:
            log.error(f"Error occurred while evaluating parameters: {e}")
            return float('inf')

    def tune_best_parameters(self, df):
        """Performs grid search to find optimal Prophet parameters per device_id."""
        param_grid = {
            'changepoint_prior_scale': [0.01, 0.05, 0.1],
            'seasonality_prior_scale': [0.1, 1.0, 10.0],
            'seasonality_mode': ['additive', 'multiplicative'],
            'interval_width': [0.95]
        }
        
        all_params = [dict(zip(param_grid.keys(), v)) for v in itertools.product(*param_grid.values())]
        best_params_per_ip = {}
        
        ips = df['device_id'].unique()
        for device_id in ips:
            print(f"\n--- Tuning parameters for device_id: {device_id} ---")
            ip_data = df[df['device_id'] == device_id][['ds', 'y']].copy()
            
            if ip_data['y'].nunique() <= 1:
                log.warning(f"Not enough variance for device_id {device_id}, using default parameters.")
                best_params_per_ip[device_id] = {
                    'changepoint_prior_scale': 0.05,
                    'seasonality_prior_scale': 10.0,
                    'seasonality_mode': 'additive',
                    'interval_width': 0.95
                }
                continue
                
            rmses = Parallel(n_jobs=-1)(delayed(self.evaluate_params)(p, ip_data) for p in all_params)
            
            best_idx = np.argmin(rmses)
            best_params_per_ip[device_id] = all_params[best_idx]
            log.info(f"Best params found for {device_id}: {all_params[best_idx]}")
            
        return best_params_per_ip
        
    def train_model(self, data):
            prep_df = data[['data_received_on', 'Cpu usage', 'device_id']].rename(
            columns={'data_received_on': 'ds', 'Cpu usage': 'y'}
        )

            prep_df['ds'] = pd.to_datetime(prep_df['ds'])

            best_params_per_ip = self.tune_best_parameters(prep_df)
            
            self.best_params_dict = best_params_per_ip

            self.fit(prep_df)

            self.save(self.model_path)

    def save(self, filepath):
        """Saves only the underlying data state to avoid namespace pickling errors."""
        state = {
            "models": self.models,
            "meta_data": self.meta_data,
            "best_params_dict": self.best_params_dict
        }
        joblib.dump(state, filepath)
        log.info(f"Meta-model state saved to {filepath}")

    @classmethod
    def load(cls, filepath):
        """Loads the state safely, supporting both old object formats and new dictionary formats."""
        state = joblib.load(filepath)
        
        if hasattr(state, 'models') and not isinstance(state, dict):
            log.info(f"Loaded legacy object-based model from {filepath}")
            return state
        
        instance = cls(model_path=filepath)
        
        instance.models = state.get("models", {})
        instance.meta_data = state.get("meta_data", {})
        instance.best_params_dict = state.get("best_params_dict", {})
        
        log.info(f"Loaded dictionary-based state from {filepath}")
        return instance

if __name__ == "__main__":
    log.info("--- Fetching Data from Cassandra ---")
    
    from_date = (pd.Timestamp.now(tz='UTC') - pd.Timedelta(days=45)).strftime('%Y-%m-%d %H:%M:%S.%f%z')
    to_date = pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%d %H:%M:%S.%f%z')

    data = fetch_cassandra_data(from_date=from_date, to_date=to_date)

    dp = data_pipeline(standard_date_column='data_received_on')
    processed_data = dp.data_processing(data)

    log.info("\n--- Initializing Training Pipeline ---")
    trainer = training_pipeline(model_path="artifacts\\generic_anomaly_model\\prophet_model.joblib")
    
    log.info("\n--- Training Prophet Models ---")
    trainer.train_model(data=processed_data) 

    log.info("\n--- All Model Training Completed Successfully ---")