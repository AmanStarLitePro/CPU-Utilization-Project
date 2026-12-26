import time
import os
import psutil
import pandas as pd
from datetime import timezone
from dotenv import load_dotenv
from cassandra.cluster import Cluster
from src.logger_config import setup_logger

load_dotenv()
log = setup_logger(__name__)

KEYSPACE_NAME = os.getenv("CASSANDRA_KEYSPACE")
TABLE_NAME = os.getenv("TABLE_NAME")
SERVICE_ID = os.getenv("SERVICE_ID")
CLIENT_ID = os.getenv("CLIENT_ID")
DEVICE_ID = os.getenv("DEVICE_ID")
IP_ADDRESS = os.getenv("IP_ADDRESS")
PROTOCOL = os.getenv("PROTOCOL")
SERVICE_NAME = os.getenv("SERVICE_NAME")

def get_cassandra_session():
    cluster = Cluster(['127.0.0.1'])
    session = cluster.connect()
    session.execute(f"CREATE KEYSPACE IF NOT EXISTS {KEYSPACE_NAME} WITH replication = {{'class': 'SimpleStrategy', 'replication_factor': '1'}};")
    session.set_keyspace(KEYSPACE_NAME)
    
    create_table_cql = f"""
    CREATE TABLE IF NOT EXISTS {KEYSPACE_NAME}.{TABLE_NAME} (
        service_id text,
        device_id text,
        protocol text,
        data_received_on timestamp,
        client_id text,
        ip text,
        monitoring_data text,
        service_name text,
        service_status text,
        PRIMARY KEY ((service_id, device_id), data_received_on)
    ) WITH CLUSTERING ORDER BY (data_received_on DESC);
    """
    session.execute(create_table_cql)
    return session

def run_telemetry_loop():
    session = get_cassandra_session()
    print("[Worker Daemon] Starting live CPU Worker ingestion into raw table...")

    insert_cql = f"""
    INSERT INTO {KEYSPACE_NAME}.{TABLE_NAME} 
    (service_id, device_id, protocol, data_received_on, client_id, ip, monitoring_data, service_name, service_status)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    
    stmt = session.prepare(insert_cql)

    try:
        while True:
            cpu_val = round(float(psutil.cpu_percent(interval=1)), 2)
            current_time = pd.Timestamp.now(tz=timezone.utc)
            timestamp_str = current_time.strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + ' UTC'

            if cpu_val >= 80:
                status_str = '{"cpu_usage":"critical"}'
            elif cpu_val >= 50:
                status_str = '{"cpu_usage":"Warning"}'
            else:
                status_str = '{"cpu_usage":"Normal"}'

            monitoring_data = f'{{"result":{{"Cpu usage":"{{\\"cpu_usage\\":{cpu_val},\\"units\\":{{\\"cpu_usage\\":\\"%\\"}}}}"}},"dryRunStatus":"Success"}}'

            session.execute(stmt, (
                SERVICE_ID,
                DEVICE_ID,
                PROTOCOL,
                current_time.to_pydatetime(),
                CLIENT_ID,
                IP_ADDRESS,
                monitoring_data,
                SERVICE_NAME,
                status_str
            ))

            print(f"[Worker] Logged CPU: {cpu_val}% | Status: {status_str} | Timestamp: {timestamp_str}")

            time.sleep(60)

    except KeyboardInterrupt:
        print("[Worker Daemon] Stopped.")
    finally:
        session.shutdown()

if __name__ == "__main__":
    run_telemetry_loop()