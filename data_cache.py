import time
import json
import redis
from fastapi import HTTPException
from querys import get_all_patient_data

# Redis configuration
redis_client = redis.Redis(
    host='10.20.35.71', 
    port=6379, 
    password='mtbc@123!', 
    decode_responses=True
)

from custom_logger import (
    log_info,
    log_error,
    update_patient_data_metric,
    update_transcribe_metric,
    log_daily_stats,
    get_client_ip
)

# Cache TTL constants
CACHE_TTL = 600  # 10 minutes for patient account-based data
CACHE_TTL_CCH = 3600  # 1 hour for CCH patient data
CACHE_TTL_FALLBACK = 300  # 5 minutes for fallback cache

def test_redis_connection():
    """Test Redis connection and return connection status"""
    try:
        response = redis_client.ping()
        print(f"Redis connection successful: {response}")
        return True
    except redis.exceptions.ConnectionError as e:
        print(f"Redis connection failed: {e}")
        return False
    except Exception as e:
        print(f"Unexpected Redis error: {e}")
        return False

def fetch_patient_data_with_cache(patient_account: str) -> tuple:
    cache_key = f"patient:{patient_account}"
    try:
        cached_data = redis_client.get(cache_key)
        if cached_data:
            return json.loads(cached_data), True
    except redis.exceptions.RedisError as e:
        log_error(f"Redis error while fetching patient data: {e}")
    
    return fetch_and_cache_patient_data(patient_account), False

def fetch_and_cache_patient_data(patient_account: str) -> dict:
    log_info(f"Fetching patient data for account from databaes: {patient_account}")
    all_patient_data = get_all_patient_data(patient_account)
    try:
        cache_key = f"patient:{patient_account}"
        redis_client.setex(
            cache_key,
            CACHE_TTL,
            json.dumps(all_patient_data)
        )
        log_info(f"Patient data for {patient_account} cached successfully.")
    except redis.exceptions.RedisError as e:
        log_error(f"Redis error while caching patient data: {e}")
    
    return all_patient_data

def get_cached_patient_data_cch() -> tuple:
    cache_key = "cch:patient_data"
    try:
        cached_data = redis_client.get(cache_key)
        if cached_data:
            print("Using cached CCH patient data")
            return json.loads(cached_data), True
    except redis.exceptions.RedisError as e:
        print(f"Redis error while fetching CCH patient data: {e}")
    
    # Data not available
    return None, False

def cache_patient_data_from_request_cch(patient_data: dict) -> None:
    """
    Cache CCH patient data from request with 1-hour expiration.
    """
    cache_key = "cch:patient_data"
    
    try:
        redis_client.setex(
            cache_key,
            CACHE_TTL_CCH,
            json.dumps(patient_data)
        )
        print("Patient data from request has been cached for 1 hour")
    except redis.exceptions.RedisError as e:
        print(f"Redis error while caching CCH patient data: {e}")

def get_any_available_patient_data(ehr_user_id: str = None) -> tuple:
    
    try:
        cached_data, is_cache = get_cached_patient_data_cch()
        if is_cache and cached_data:
            return cached_data, "cch_cache"
    except Exception as e:
        print(f"Error fetching CCH cache: {e}")
    
    if ehr_user_id:
        try:
            user_cache_key = f"user:{ehr_user_id}:last_patient"
            cached_patient_key = redis_client.get(user_cache_key)
            if cached_patient_key:
                # Try to get the patient data for this user's last accessed patient
                patient_data = redis_client.get(cached_patient_key)
                if patient_data:
                    print(f"Using user-specific cached patient data for user {ehr_user_id}")
                    return json.loads(patient_data), "user_specific_cache"
        except redis.exceptions.RedisError as e:
            print(f"Redis error while fetching user-specific cache: {e}")
    
    # Strategy 3: Try to get any recent patient data (fallback)
    try:
        fallback_key = "fallback:recent_patient_data"
        cached_data = redis_client.get(fallback_key)
        if cached_data:
            print("Using fallback cached patient data")
            return json.loads(cached_data), "fallback_cache"
    except redis.exceptions.RedisError as e:
        print(f"Redis error while fetching fallback cache: {e}")
    
    return None, "no_cache_available"

def cache_user_patient_association(ehr_user_id: str, patient_account: str) -> None:
    
    if not ehr_user_id or not patient_account:
        return
    
    try:
        user_cache_key = f"user:{ehr_user_id}:last_patient"
        patient_cache_key = f"patient:{patient_account}"
        
        redis_client.setex(user_cache_key, CACHE_TTL_FALLBACK, patient_cache_key)
        print(f"Cached user-patient association: {ehr_user_id} -> {patient_account}")
    except redis.exceptions.RedisError as e:
        print(f"Redis error while caching user-patient association: {e}")

def cache_fallback_patient_data(patient_data: dict) -> None:
    
    try:
        fallback_key = "fallback:recent_patient_data"
        redis_client.setex(
            fallback_key,
            CACHE_TTL_FALLBACK,
            json.dumps(patient_data)
        )
    except redis.exceptions.RedisError as e:
        log_error(f"Redis error while caching fallback data: {e}")

def get_cache_stats() -> dict:
    """
    Get Redis cache statistics for monitoring purposes.
    """
    try:
        info = redis_client.info()
        stats = {
            "connected_clients": info.get("connected_clients", 0),
            "used_memory": info.get("used_memory_human", "Unknown"),
            "keyspace_hits": info.get("keyspace_hits", 0),
            "keyspace_misses": info.get("keyspace_misses", 0),
            "connection_status": "connected"
        }
        
        # Calculate hit rate
        hits = stats["keyspace_hits"]
        misses = stats["keyspace_misses"]
        total = hits + misses
        hit_rate = (hits / total * 100) if total > 0 else 0
        stats["hit_rate_percentage"] = f"{hit_rate:.2f}%"
        
        return stats
    except redis.exceptions.RedisError as e:
        return {
            "connection_status": "error",
            "error_message": str(e)
        }

def clear_cache_by_pattern(pattern: str) -> int:
    """
    Clear cache entries matching a specific pattern.
    Returns number of keys deleted.
    """
    try:
        keys = redis_client.keys(pattern)
        if keys:
            deleted_count = redis_client.delete(*keys)
            print(f"Cleared {deleted_count} cache entries matching pattern: {pattern}")
            return deleted_count
        return 0
    except redis.exceptions.RedisError as e:
        print(f"Redis error while clearing cache: {e}")
        return 0