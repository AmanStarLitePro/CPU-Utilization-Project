from pydantic import BaseModel, Field
from fastapi import APIRouter, HTTPException
from src.logger_config import setup_logger
import warnings
from src.utils.cassandra_utils import fetch_cassandra_data
from src.api.dependencies import get_cassandra_session
from typing import Optional

log = setup_logger(__name__)
 
warnings.filterwarnings('ignore')

router = APIRouter(prefix="/fetch_data", tags=["Fetching Cassandra  Data"])

class RequestQuery(BaseModel):
    service_id: str = Field(default="", description="service id for data fetching")
    device_id: str = Field(default="", description="device id for data fetching")
    ip : str = Field(default="", description="ip for data fetching")
    service_name : str = Field(default="", description="service name for data fetching")
    service_status : str = Field(default="", description="service status for data fetching")
    from_date: str = Field(default="", description="start data from when data fetching required")
    to_date: str = Field(default="", description="start data upto when data fetching required")

@router.post("/")
def fetch__data(request: RequestQuery):
    service_id = request.service_id
    device_id = request.device_id
    ip = request.ip
    service_name = request.service_name
    service_status = request.service_status
    from_date = request.from_date
    to_date = request.to_date

    data = None
    try:
        log.info("[fetch_data][fetch__data] fetching  data.............")
        data = fetch_cassandra_data(service_id=service_id, device_id=device_id, ip=ip, service_name=service_name, service_status=service_status, from_date=from_date, to_date=to_date, session=get_cassandra_session())
        log.info(f"[fetch_data][fetch__data]  data : {data}")
    except HTTPException as e:
        log.error(f"[fetch_data][fetch__data] Exception raised on fetching data : {e}")
    
    return data