import time
import warnings
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from fastapi import APIRouter, HTTPException, Depends
from cassandra.cluster import Session
from src.logger_config import setup_logger
from src.api.dependencies import get_cassandra_session
from src.components.anomaly_functions import (
    count_latest_alarms_from_db,
    fetch_latest_alarm_states_from_cassandra,
    save_data_to_cassandra,
    fetch_data_from_cassandra,
    test_alert_logic,
    train_model,
    plot_static_anomaly_data,
    fetch_metrics_with_anomaly_flag,
    update_alarm_flags_in_db
)
from src.utils.config_utils import save_user_configuration_to_db
from src.utils.cassandra_utils import get_user_configuration_from_db

log = setup_logger(__name__)
warnings.filterwarnings('ignore')

router = APIRouter(prefix="/cpu_utilization", tags=["Fetching Cassandra  Data"])

class DataQueryRequest(BaseModel):
    service_id: str = Field(..., description="service_id")
    from_date: Optional[str] = Field(default=None, description="Start date")
    to_date: Optional[str] = Field(default=None, description="End date")
    device_id: Optional[str] = Field(default=None, description="Device ID")
    client_id: Optional[str] = Field(default=None, description="Client ID")
    severity: Optional[str] = Field(
        default=None, 
        description="Filter by severity (normal, warning, critical, ai_alert)"
    )
    limit: int = Field(default=1000, description="Record limit")

class FetchDataRequest(BaseModel):
    ticket: str = Field(None, description="Ticket ID")
    ticket_type: Optional[str] = Field(None, description="Ticket Type")
    account_id: str = Field(None, description="Account ID")
    software_id: str = Field(None, description="Software ID")
    service_id: str = Field(None, description="service_id")
    from_date: Optional[str] = Field(default=None, description="Start date")
    to_date: Optional[str] = Field(default=None, description="End date")
    device_id: Optional[str] = Field(default=None, description="Device ID")
    client_id: Optional[str] = Field(default=None, description="Client ID")
    severity: Optional[str] = Field(
        default=['warning', 'critical'], 
        description="Filter by severity (normal, warning, critical)"
    )
    alarm_names: Optional[List[str]] = Field(default=["Alarm_Static_CPU", "Alarm_AI_Anomaly"])
    include_trends: Optional[bool] = Field(default=False)
    limit: int = Field(default=1000, description="Record limit")

class ModelTrainingRequest(BaseModel):
    days_training: int = Field(default=45, description="Number of days to use for training the model")

class AlertConfig(BaseModel):
    cpu_threshold: float = Field(default=90.0, description="Hard CPU limit")
    warning_hits: int = Field(default=2, description="Consecutive hits for warning")
    critical_hits: int = Field(default=3, description="Consecutive hits for critical")

class StoreAlertsRequest(DataQueryRequest):
    static_cpu_alarm_config: Optional[Dict[str, Any]] = Field(default_factory=dict)
    ai_anomaly_alarm_config: Optional[Dict[str, Any]] = Field(default_factory=dict)
    maintenance_alarms: Optional[List[str]] = Field(default=[], description="List of alarms to force into maintenance state (-3)")

class TestAlertRequest(BaseModel):
    data: List[Dict[str, Any]] = Field(..., description="Raw JSON sensor data")
    static_cpu_alarm_config: Optional[Dict[str, Any]] = Field(default_factory=dict)
    ai_anomaly_alarm_config: Optional[Dict[str, Any]] = Field(default_factory=dict)
    maintenance_alarms: Optional[List[str]] = Field(default=[])

class UpdateAlarmFlagRequest(BaseModel):
    service_id: str = Field(..., description="Service ID")
    device_id: str = Field(..., description="Device ID")
    client_id: Optional[str] = Field(default=None, description="Client ID")
    timestamp: str = Field(..., description="Exact timestamp to acknowledge")
    alarm_name: str = Field(..., description="Specify the exact alarm (e.g., 'Alarm_Static_CPU')")
    acknowledged: Optional[int] = Field(default=1, description="1 for acknowledged, 0 for unseen")

class GraphAnalysisRequest(BaseModel):
    service_id: str = Field(..., description="Service ID")
    from_date: str = Field(..., description="Start timestamp ISO format")
    to_date: str = Field(..., description="End timestamp ISO format")
    device_id: Optional[str] = Field(default=None, description="Device ID")
    alarm_name: Optional[str] = Field(default=None, description="Alarm type to correlate")

class SaveUserConfigRequest(BaseModel):
    service_id: str = Field(..., description="Service ID")
    device_id: str = Field(default="DEFAULT", description="Device ID")
    client_id: Optional[str] = Field(default="", description="Client ID")
    static_cpu_alarm_config: Optional[Dict[str, Any]] = Field(default_factory=dict)
    ai_anomaly_alarm_config: Optional[Dict[str, Any]] = Field(default_factory=dict)
    maintenance_alarms: Optional[List[str]] = Field(default_factory=list)

class fetchConfigRequest(BaseModel):
    service_id: str = Field(..., description="Service ID")
    device_id: Optional[str] = Field(default=None, description="Device ID")

@router.put("/update_flags")
def update_flags_endpoint(
    request: UpdateAlarmFlagRequest, 
    session: Session = Depends(get_cassandra_session)
):
    log.info(f"[cpu_utilization] PUT /update_flags received for device: {request.device_id}")
    try:
        if session is None:
            raise HTTPException(status_code=503, detail="Database session not found.")
            
        payload = request.model_dump()
        if isinstance(payload.get('acknowledged'), bool):
            payload['acknowledged'] = 1 if payload['acknowledged'] else 0

        result = update_alarm_flags_in_db(payload, session)
        return result
    except Exception as e:
        log.error(f"[cpu_utilization] Unexpected error in update_flags_endpoint: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/fetch_graph_analysis")
def fetch_graph_analysis_endpoint(
    request: GraphAnalysisRequest, 
    session: Session = Depends(get_cassandra_session)
) -> Dict[str, Any]:
    """
    Fetches continuous raw CPU data and correlates it with alert history
    to mark points as anomalies (true/false) for frontend charting.
    """
    try:
        data_records = fetch_metrics_with_anomaly_flag(
            session=session,
            service_id=request.service_id,
            from_date=request.from_date,
            to_date=request.to_date,
            device_id=request.device_id,
            alarm_name=request.alarm_name
        )
        return {
            "status": "SUCCESS",
            "data": data_records,
            "count": len(data_records)
        }
    except Exception as e:
        log.error(f"[API] Error in /fetch_graph_analysis: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to fetch graph analysis: {str(e)}")    

@router.post("/store_alerts")
def store_alerts(request: StoreAlertsRequest, session: Session = Depends(get_cassandra_session)):
    start_time = time.time()
    try:
        response = save_data_to_cassandra(
            service_id=request.service_id, 
            device_id=request.device_id,
            session=session,
            static_cpu_alarm_config=request.static_cpu_alarm_config,
            ai_anomaly_alarm_config=request.ai_anomaly_alarm_config,
            maintenance_alarms=request.maintenance_alarms
        )
    except Exception as e:
        log.error(f"[API] POST /store_alerts encountered a fatal error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error saving data to cassandra table : {e}")

    duration = time.time() - start_time
    log.info(f"[API] POST /store_alerts completed successfully in {duration:.2f}s with response status: {response.get('status')}")
    return response

@router.post("/fetch_historical_data")
def fetch_historical_data_endpoint(
    request: FetchDataRequest, 
    session: Session = Depends(get_cassandra_session)
) -> Dict[str, Any]:
    """Fetches the raw, historical log of all alerts from the Cassandra table."""
    request_params = request.model_dump()
    
    data_records = fetch_data_from_cassandra(
        session=session,
        params=request_params 
    )
    
    final_response = {
        "data": data_records[:request.limit],
        "count": len(data_records)
    }

    # plot_static_anomaly_data(api_response=final_response)
    
    return final_response

@router.post("/fetch_latest_alerts")
def fetch_latest_alerts_endpoint(request: FetchDataRequest, session: Session = Depends(get_cassandra_session)):
    data_records = fetch_latest_alarm_states_from_cassandra(request.model_dump(), session)
    return {"data": data_records, "count": len(data_records)}

@router.post("/count_latest_alerts", response_model=Dict[str, Dict[str, int]])
def count_latest_alerts_endpoint(request: FetchDataRequest, session: Session = Depends(get_cassandra_session)):
    return count_latest_alarms_from_db(request.model_dump(), session)
    
@router.post("/test_alert")
def test_alert_endpoint(request: TestAlertRequest):
    try:
        results = test_alert_logic(
            records=request.data,
            static_cpu_alarm_config=request.static_cpu_alarm_config,
            ai_anomaly_alarm_config=request.ai_anomaly_alarm_config,
            maintenance_alarms=request.maintenance_alarms
        )
        return {"status": "SUCCESS", "alert_count": len(results), "results": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Testing failed: {str(e)}")

@router.post("/train_model")
def train_model_endpoint(
    request: ModelTrainingRequest,
    session: Session = Depends(get_cassandra_session)
) -> Dict[str, Any]:
    """Triggers the model training process for the specified number of days."""
    try:
        log.info(f"[cpu_utilization][train_model] Starting model training for the past {request.days_training} days.")
        train_model(session=session, days_training=request.days_training)  # <--- Pass session here
        log.info(f"[cpu_utilization][train_model] Model training completed successfully.")
        return {"message": f"Model training completed for the past {request.days_training} days."}
    except Exception as e:
        log.error(f"[cpu_utilization][train_model] Error during model training: {e}")
        raise HTTPException(status_code=500, detail=f"Error during model training: {e}")

@router.post("/config/save")
def save_config_endpoint(
    request: SaveUserConfigRequest, 
    session: Session = Depends(get_cassandra_session)
):
    """Frontend call to store user-based configurations directly into Cassandra."""
    success = save_user_configuration_to_db(session, request.model_dump())
    if not success:
        raise HTTPException(status_code=500, detail="Failed to save configuration to database.")
    return {"status": "SUCCESS", "message": "User configuration saved successfully."}

@router.post("/config/fetch")
def fetch_config_endpoint(
    request: fetchConfigRequest,
    session: Session = Depends(get_cassandra_session)
):
    """Fetch user configurations from Cassandra for backend features."""
    configs = get_user_configuration_from_db(session, request.service_id, request.device_id)
    return {"status": "SUCCESS", "data": configs}