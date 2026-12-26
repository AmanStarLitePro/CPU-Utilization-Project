import time
from datetime import timezone
from typing import List, Dict, Any, Optional
import os
import json
from src.logger_config import setup_logger
import pandas as pd
from cassandra.cluster import Session
from src.logger_config import setup_logger

log = setup_logger(__name__)

KEYSPACE_NAME = os.getenv("CASSANDRA_KEYSPACE", "")
CONFIG_TABLE_NAME = os.getenv("CONFIG_TABLE_NAME")

def create_user_configuration_table_if_not_exists(session: Session) -> bool:
    """
    Creates the user_alarm_configurations table in Cassandra if it does not already exist,
    ensuring the schema is ready before any configuration data is saved.
    """
    CREATE_CONFIG_TABLE_CQL = f"""
    CREATE TABLE IF NOT EXISTS {KEYSPACE_NAME}.{CONFIG_TABLE_NAME} (
        service_id text,
        device_id text,
        client_id text,
        updated_at timestamp,
        static_cpu_alarm_config text,
        ai_anomaly_alarm_config text,
        maintenance_alarms list<text>,
        PRIMARY KEY (service_id, device_id)
    );
    """
    try:
        session.execute(CREATE_CONFIG_TABLE_CQL)
        log.info(f"Table '{KEYSPACE_NAME}.{CONFIG_TABLE_NAME}' verified or created successfully.")
        return True
    except Exception as e:
        log.error(f"Failed to create user configuration table: {e}")
        return False

def save_user_configuration_to_db(session: Session, config_data: Dict[str, Any]) -> bool:
    """Ensures the table exists, then saves or updates user-defined alert configurations in Cassandra."""
    
    table_created = create_user_configuration_table_if_not_exists(session)
    if not table_created:
        return False

    query = f"""
        INSERT INTO {KEYSPACE_NAME}.{CONFIG_TABLE_NAME}
        (service_id, device_id, client_id, updated_at, static_cpu_alarm_config, ai_anomaly_alarm_config, maintenance_alarms)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """
    try:
        stmt = session.prepare(query)
        session.execute(stmt, (
            str(config_data.get('service_id')),
            str(config_data.get('device_id',)),
            str(config_data.get('client_id')),
            pd.Timestamp.now(tz=timezone.utc).to_pydatetime(),
            json.dumps(config_data.get('static_cpu_alarm_config', {})),
            json.dumps(config_data.get('ai_anomaly_alarm_config', {})),
            config_data.get('maintenance_alarms', [])
        ))
        return True
    except Exception as e:
        log.error(f"Failed to save user configuration: {e}")
        return False