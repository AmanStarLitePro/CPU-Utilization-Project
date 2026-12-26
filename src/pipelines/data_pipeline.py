import pandas as pd
import json
from typing import List, Dict, Any

class data_pipeline:
    def __init__(self, standard_date_column='data_received_on'):
        self.standard_date_column = standard_date_column

    def extract_data(self, row):
        try:
            if 'monitoring_data' not in row or not row['monitoring_data']:
                return pd.Series({'metric_value': None, 'dryRunStatus': None, 'units': None})

            outer_json = json.loads(row['monitoring_data'])
            dry_run_status = outer_json.get('dryRunStatus')
            
            results_dict = outer_json.get('result', {})
            inner_json_str = list(results_dict.values())[0] if results_dict else '{}'
            inner_data = json.loads(inner_json_str)
            
            units_dict = inner_data.get('units', {})
            unit_val = list(units_dict.values())[0] if units_dict else None
            
            if 'units' in inner_data:
                del inner_data['units']
                
            metric_val = list(inner_data.values())[0] if inner_data else None
            
            return pd.Series({
                'metric_value': metric_val, 
                'dryRunStatus': dry_run_status, 
                'units': unit_val
            })
            
        except (json.JSONDecodeError, KeyError, TypeError, AttributeError, IndexError):
            return pd.Series({'metric_value': None, 'dryRunStatus': None, 'units': None})
    
    def extract_status(self, status_str):
        try:
            if not status_str:
                return None
            data = json.loads(status_str)
            return list(data.values())[0] if data else None
        except (json.JSONDecodeError, AttributeError, TypeError):
            return None
    
    def data_processing(self, records: List[Dict[str, Any]], STANDARD_DATE_COLUMN: str = 'data_received_on') -> pd.DataFrame:
        expected_cols = [STANDARD_DATE_COLUMN, 'Cpu usage', 'device_id', 'service_id', 'client_id']
        
        if not records: 
            return pd.DataFrame(columns=expected_cols)
        
        df = pd.DataFrame(records)

        if STANDARD_DATE_COLUMN not in df.columns and 'timestamp' in df.columns:
            df[STANDARD_DATE_COLUMN] = df['timestamp']

        if STANDARD_DATE_COLUMN in df.columns:
            df[STANDARD_DATE_COLUMN] = pd.to_datetime(df[STANDARD_DATE_COLUMN], errors='coerce')
            if df[STANDARD_DATE_COLUMN].dt.tz is not None:
                df[STANDARD_DATE_COLUMN] = df[STANDARD_DATE_COLUMN].dt.tz_localize(None)

        if 'monitoring_data' in df.columns and 'service_status' in df.columns:
            df[['metric_value', 'dryRunStatus', 'units']] = df.apply(self.extract_data, axis=1)
            df['status_severity'] = df['service_status'].apply(self.extract_status)
            df = df.drop(columns=["monitoring_data", "service_status"], errors='ignore')

            group_cols = [c for c in [STANDARD_DATE_COLUMN, 'device_id', 'service_id', 'client_id', 'dryRunStatus', 'units', 'status_severity'] if c in df.columns]
            
            aggregated = df.groupby(group_cols, dropna=False)['metric_value'].agg('first')
            result_df = aggregated.reset_index().rename(columns={'metric_value': 'Cpu usage'})
        else:
            result_df = df.copy()
            if 'cpu_usage' in result_df.columns and 'Cpu usage' not in result_df.columns:
                result_df = result_df.rename(columns={'cpu_usage': 'Cpu usage'})

        for col in expected_cols:
            if col not in result_df.columns:
                result_df[col] = None

        result_df = result_df.sort_values(STANDARD_DATE_COLUMN, ignore_index=True)
        return result_df