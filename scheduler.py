import logging
from datetime import datetime
from apscheduler.schedulers.blocking import BlockingScheduler
from dotenv import load_dotenv
import os
from src.api.dependencies import get_cassandra_session
from src.utils.cassandra_utils import get_user_configuration_from_db
from src.components.anomaly_functions import save_data_to_cassandra

load_dotenv()

TARGET_SERVICE_ID = "f9a8b7c6-d5e4-4321-9876-0a1b2c3d4e5f" 
TARGET_DEVICE_ID = ""

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def saving_anomalies():
    """Worker function to fetch latest configurations from Cassandra and execute direct alert evaluations."""
    logger.info("Starting scheduled anomaly storage cycle (direct execution)...")
    
    session = None
    try:
        session = get_cassandra_session()
        if not session:
            logger.error("FAILED | Could not establish Cassandra session.")
            return

        configs_data = get_user_configuration_from_db(
            session=session, 
            service_id=TARGET_SERVICE_ID, 
            device_id=TARGET_DEVICE_ID if TARGET_DEVICE_ID else None
        )
        
        if not configs_data:
            logger.warning(f"No user configurations found for service_id: {TARGET_SERVICE_ID}. Skipping cycle.")
            return

        for user_config in configs_data:
            service_id = user_config.get("service_id")
            device_id = user_config.get("device_id")
            
            static_config = user_config.get("static_cpu_alarm_config", {})
            ai_config = user_config.get("ai_anomaly_alarm_config", {})
            maintenance = user_config.get("maintenance_alarms", [])

            logger.info(f"Evaluating alerts directly for Service: {service_id} | Device: {device_id}")
            
            response = save_data_to_cassandra(
                session=session,
                service_id=service_id,
                device_id=device_id,
                static_cpu_alarm_config=static_config,
                ai_anomaly_alarm_config=ai_config,
                maintenance_alarms=maintenance
            )
            
            logger.info(f"SUCCESS | Device {device_id} | Result: {response}")

    except Exception as e:
        logger.error(f"ERROR | Failed during direct scheduler cycle: {str(e)}", exc_info=True)

if __name__ == "__main__":
    scheduler = BlockingScheduler()
    scheduler.add_job(saving_anomalies, 'interval', minutes=1, next_run_time=datetime.now())
    
    logger.info("Direct Anomaly Storage Scheduler Started [Interval: Every 1 Minute]")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler shut down successfully.")