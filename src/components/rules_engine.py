import pandas as pd
import numpy as np
from typing import Dict, Any, List
from src.logger_config import setup_logger
from src.components.alert_registry import STATE_TO_ID

log = setup_logger(__name__)

STATE_REGISTRY = {0: "normal", 1: "warning", -1: "critical"}
STATE_TO_ID = {v: k for k, v in STATE_REGISTRY.items()}

def calculate_state_from_hits(df_index, raw_hit: pd.Series, sorted_rules: List[Dict], hist_states: pd.Series = None) -> pd.Series:
    """Counts consecutive breaches and assigns state severity."""
    
    if hist_states is not None and not hist_states.empty:
        hist_raw_hits = (hist_states != STATE_TO_ID.get("normal", 0)).astype(int)
        combined_hits = pd.concat([hist_raw_hits, raw_hit]).reset_index(drop=True)
    else:
        combined_hits = raw_hit
        
    reset_blocks = (combined_hits == 0).cumsum()
    consecutive_count = combined_hits.groupby(reset_blocks).cumsum()

    if hist_states is not None and not hist_states.empty:
        consecutive_count = pd.Series(consecutive_count.iloc[len(hist_states):].values, index=df_index)
    
    log.debug(f"[Rules Engine] Max consecutive hits detected in this window: {consecutive_count.max()}")
    
    status_series = pd.Series(STATE_TO_ID["normal"], index=df_index)
    for rule in sorted_rules:
        status_series[consecutive_count >= rule['hits_required']] = rule['state_val']
        
    return status_series.astype(int)

def check_cpu_threshold(df: pd.DataFrame, rule_configs: Dict[str, Any] = None, hist_states: pd.DataFrame = None) -> pd.DataFrame:
    config = rule_configs or {}
    cpu_threshold = config.get('cpu_threshold', 90.0)
    
    state_rules = config.get('state_rules', [
        {"state_val": 1, "hits_required": config.get('warning_hits', 2)},
        {"state_val": -1, "hits_required": config.get('critical_hits', 3)}
    ])
    sorted_rules = sorted(state_rules, key=lambda x: x['hits_required'])

    result_df = df.copy()
    result_df['severity_code'] = 0
    
    for device_id, group in result_df.groupby('device_id'):
        dev_config = config.get("device_overrides", {}).get(device_id, config)
        
        cpu_threshold = dev_config.get('cpu_threshold', 90.0)
        
        state_rules = dev_config.get('state_rules', [
            {"state_val": 1, "hits_required": dev_config.get('warning_hits', 2)},
            {"state_val": -1, "hits_required": dev_config.get('critical_hits', 3)}
        ])
        sorted_rules = sorted(state_rules, key=lambda x: x['hits_required'])

        raw_hit = (group['y'] > cpu_threshold).astype(int)
        
        device_hist = None
        if hist_states is not None and not hist_states.empty:
            dev_hist_df = hist_states[hist_states['device_id'] == device_id]
            if 'Alarm_Static_CPU' in dev_hist_df.columns and 'System_Baseline' in dev_hist_df.columns:
                device_hist = dev_hist_df['Alarm_Static_CPU'].fillna(dev_hist_df['System_Baseline']).reset_index(drop=True)
            elif 'Alarm_Static_CPU' in dev_hist_df.columns:
                device_hist = dev_hist_df['Alarm_Static_CPU'].reset_index(drop=True)
            elif 'System_Baseline' in dev_hist_df.columns:
                device_hist = dev_hist_df['System_Baseline'].reset_index(drop=True)

        result_df.loc[group.index, 'severity_code'] = calculate_state_from_hits(
            group.index, raw_hit, sorted_rules, device_hist
        )

    return result_df[['ds', 'device_id', 'severity_code']]