import os
import pandas as pd
from typing import Any, List, Dict
from datetime import timezone
from src.logger_config import setup_logger
from fastapi import HTTPException
from cassandra.cluster import Session
from cassandra.query import SimpleStatement, ConsistencyLevel
from dotenv import load_dotenv
import json

load_dotenv()
log = setup_logger(__name__)

KEYSPACE_NAME = os.getenv("CASSANDRA_KEYSPACE", "")
TABLE_NAME = os.getenv("TABLE_NAME")
CONFIG_TABLE_NAME = os.getenv("CONFIG_TABLE_NAME")

def _row_to_dict(row) -> Dict:
    """Helper to format a Cassandra row into your exact dictionary schema."""
    ts = row.data_received_on
    formatted_ts = None
    if ts:
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        formatted_ts = ts.strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + ' UTC'

    return {
        "device_id": row.device_id,
        "service_id": row.service_id,
        "protocol": row.protocol,
        "data_received_on": formatted_ts,
        "client_id": row.client_id,
        "ip": row.ip,
        "monitoring_data": row.monitoring_data,
        "service_name": row.service_name,
        "service_status": row.service_status
    }

def fetch_live_cassandra_data(
        service_id: str = "",
        device_id: str = "",
        session: Session = None
) -> List[Dict]:
    """Fetches live records with optional service_id and device_id filtering."""
    where_clauses = []
    query_params = []

    if service_id:
        where_clauses.append("service_id = %s")
        query_params.append(service_id)
    if device_id:
        where_clauses.append("device_id = %s")
        query_params.append(device_id)

    where_stmt = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
    
    query = f"""
        SELECT device_id, service_id, protocol, data_received_on, client_id, ip, monitoring_data, service_name, service_status
        FROM {KEYSPACE_NAME}.{TABLE_NAME}
        {where_stmt}
        LIMIT 10 ALLOW FILTERING;
    """
    try:
        statement = SimpleStatement(query, consistency_level=ConsistencyLevel.LOCAL_QUORUM)
        rows = session.execute(statement, query_params)
        return [_row_to_dict(row) for row in rows]
    except Exception as e:
        log.error(f"Failed to fetch live data: {e}")
        raise HTTPException(status_code=500, detail=str(e))

def fetch_cassandra_data(
        service_id: str = "",
        device_id: str = "",
        ip: str = "",
        service_name: str = "",
        service_status: str = "",
        from_date: str = "",
        to_date: str = "",
        session: Session = None
) -> List[Dict]:
    """Fetches historical records dynamically respecting all 7 filter fields with flexible status matching."""
    where_clauses = []
    query_params = []

    if service_id:
        where_clauses.append("service_id = %s")
        query_params.append(service_id)

    if device_id:
        where_clauses.append("device_id = %s")
        query_params.append(device_id)

    if ip:
        where_clauses.append("ip = %s")
        query_params.append(ip)

    if service_name:
        where_clauses.append("service_name = %s")
        query_params.append(service_name)

    if service_status:
        clean_status = service_status.lower().strip()
        formatted_status = f'{{"cpu_usage":"{clean_status}"}}'
            
        where_clauses.append("service_status = %s")
        query_params.append(formatted_status)

    if from_date:
        where_clauses.append("data_received_on >= %s")
        query_params.append(pd.to_datetime(from_date).to_pydatetime())

    if to_date:
        where_clauses.append("data_received_on <= %s")
        query_params.append(pd.to_datetime(to_date).to_pydatetime())

    where_stmt = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
    
    query = f"""
        SELECT device_id, service_id, protocol, data_received_on, client_id, ip, monitoring_data, service_name, service_status
        FROM {KEYSPACE_NAME}.{TABLE_NAME}
        {where_stmt}
        ALLOW FILTERING;
    """
    
    try:
        statement = SimpleStatement(query, consistency_level=ConsistencyLevel.LOCAL_QUORUM)
        rows = session.execute(statement, query_params)
        return [_row_to_dict(row) for row in rows]
    except Exception as e:
        log.error(f"Failed to fetch filtered Cassandra data: {e}")
        raise HTTPException(status_code=500, detail=str(e))

def get_user_configuration_from_db(session: Session, service_id: str, device_id: str = None) -> List[Dict[str, Any]]:
    """Fetches user-defined configurations from Cassandra to replace external IKON lookups."""
    try:
        if device_id:
            query = f"SELECT * FROM {KEYSPACE_NAME}.{CONFIG_TABLE_NAME} WHERE service_id = %s AND device_id = %s"
            rows = session.execute(query, (service_id, device_id))
        else:
            query = f"SELECT * FROM {KEYSPACE_NAME}.{CONFIG_TABLE_NAME} WHERE service_id = %s ALLOW FILTERING"
            rows = session.execute(query, (service_id,))
            
        results = []
        for row in rows:
            results.append({
                "service_id": row.service_id,
                "device_id": row.device_id,
                "client_id": row.client_id,
                "timestamp": row.updated_at.isoformat() if row.updated_at else None,
                "static_cpu_alarm_config": json.loads(row.static_cpu_alarm_config) if row.static_cpu_alarm_config else {},
                "ai_anomaly_alarm_config": json.loads(row.ai_anomaly_alarm_config) if row.ai_anomaly_alarm_config else {},
                "maintenance_alarms": row.maintenance_alarms or []
            })
        return results
    except Exception as e:
        log.error(f"Failed to fetch user configuration from DB: {e}")
        return []
    