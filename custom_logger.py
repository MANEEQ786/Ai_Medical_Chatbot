# custom_logger.py
import logging
from logging.handlers import TimedRotatingFileHandler
import os
from threading import Lock
from fastapi import Request

# Create the log_folder directory if it doesn't exist.
LOG_DIR = "log_folder"
os.makedirs(LOG_DIR, exist_ok=True)

# Set up the logger with a TimedRotatingFileHandler.
logger = logging.getLogger("app_logger")
logger.setLevel(logging.INFO)

# The handler rotates the file at midnight; older logs are renamed with the date.
handler = TimedRotatingFileHandler(
    os.path.join(LOG_DIR, "info.log"),
    when="midnight",
    interval=1,
    backupCount=365
)
handler.suffix = "%Y-%m-%d"
formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
handler.setFormatter(formatter)
logger.addHandler(handler)

# Global metrics to track endpoint usage.
metrics_lock = Lock()
metrics = {
    "unique_users": set(),  # Store client IP addresses
    "patient_data_count": 0,
    "transcribe_count": 0
}

def log_info(message: str):
    logger.info(message)

def log_error(message: str):
    logger.error(message)

def get_client_ip(req) -> str:
    x_forwarded_for = req.headers.get("x-forwarded-for")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return req.remote_addr  # Use Flask's request attribute for the client IP

def update_patient_data_metric(user_ip: str):
    with metrics_lock:
        metrics["unique_users"].add(user_ip)
        metrics["patient_data_count"] += 1

def update_transcribe_metric(user_ip: str):
    with metrics_lock:
        metrics["unique_users"].add(user_ip)
        metrics["transcribe_count"] += 1

def get_and_reset_metrics():
    with metrics_lock:
        current_metrics = {
            "unique_users": len(metrics["unique_users"]),
            "patient_data_count": metrics["patient_data_count"],
            "transcribe_count": metrics["transcribe_count"]
        }
        # Reset the counters for the next day.
        metrics["unique_users"].clear()
        metrics["patient_data_count"] = 0
        metrics["transcribe_count"] = 0
    return current_metrics

def log_daily_stats():
    stats = get_and_reset_metrics()
    log_info(
        f"Daily Stats - Unique Users: {stats['unique_users']}, "
        f"/patient_data: {stats['patient_data_count']}, "
        f"/transcribe: {stats['transcribe_count']}"
    )
