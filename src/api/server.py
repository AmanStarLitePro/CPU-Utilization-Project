from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import asyncio
import os
from dotenv import load_dotenv
from src.api.routers import fetch_data, cpu_utilization
from src.logger_config import setup_logger
from src.utils.worker import run_telemetry_loop

load_dotenv()
log = setup_logger(__name__)

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("[Server Lifespan] Starting background telemetry worker...")
    worker_task = asyncio.create_task(asyncio.to_thread(run_telemetry_loop))
    
    yield
    
    log.info("[Server Lifespan] Shutting down telemetry worker...")
    worker_task.cancel()
    try:
        await worker_task
    except asyncio.CancelledError:
        log.info("[Server Lifespan] Telemetry worker stopped successfully.")

app = FastAPI(
    title="Fast API",
    description="APIs for ITSM AI & Rule-Based Smart Alert Routing System",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(fetch_data.router)
app.include_router(cpu_utilization.router)

@app.get("/")
def root():
    '''Basic health check endpoint.'''
    return {"status": "ok", "pipeline_loaded": hasattr(app.state, 'pipeline') and app.state.pipeline is not None}

if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    workers = int(os.getenv("WORKERS", 2))
    
    import sys
    is_production = "--prod" in sys.argv or os.getenv("ENVIRONMENT", "development") == "production"
    
    if is_production:
        uvicorn.run("src.api.server:app", host="0.0.0.0", port=port, workers=workers)
    else:
        uvicorn.run("src.api.server:app", host="0.0.0.0", port=port, reload=True)