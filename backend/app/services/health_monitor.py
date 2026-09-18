"""
Health Monitor Service
Monitors all services and external APIs
"""
import httpx
from typing import Dict, Any, List

from app.utils.clock import naive_utcnow


INTERNAL_SERVICES = [
    {"name": "frontend", "url": "http://localhost:3000", "type": "internal"},
    {"name": "backend", "url": "http://localhost:8000", "type": "internal"},
]

EXTERNAL_APIS = [
    {"name": "kraken", "url": "https://api.kraken.com/0/public/Time", "type": "external_api"},
    {"name": "yahoo_finance", "url": "https://query1.finance.yahoo.com/v8/finance/chart/AAPL", "type": "external_api"},
    {"name": "openrouter", "url": "https://openrouter.ai/api/v1/models", "type": "external_api"},
    {"name": "adzuna", "url": "https://api.adzuna.com/v1/api/jobs/gb/search/1", "type": "external_api"},
    {"name": "reed", "url": "https://www.reed.co.uk/api/1/search", "type": "external_api"},
]


async def check_service(service: Dict[str, str]) -> Dict[str, Any]:
    start = naive_utcnow()
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(service["url"], timeout=5.0)
            response.raise_for_status()
            end = naive_utcnow()
            response_time = (end - start).total_seconds() * 1000
            return {
                "service_name": service["name"],
                "service_type": service.get("type", "internal"),
                "status": "green",
                "last_check": naive_utcnow(),
                "response_time_ms": response_time,
                "error_message": None,
                "uptime_percent": 100.0,
            }
    except Exception as e:
        end = naive_utcnow()
        response_time = (end - start).total_seconds() * 1000
        return {
            "service_name": service["name"],
            "service_type": service.get("type", "internal"),
            "status": "red",
            "last_check": naive_utcnow(),
            "response_time_ms": response_time,
            "error_message": str(e),
            "uptime_percent": 0.0,
        }


async def check_all_services() -> List[Dict[str, Any]]:
    results = []
    for service in INTERNAL_SERVICES + EXTERNAL_APIS:
        result = await check_service(service)
        results.append(result)
    return results