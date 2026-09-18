"""
Job Scraper Service
Fetches jobs from Adzuna, Reed, GitHub Jobs APIs
"""
import httpx
from typing import List, Dict, Any

from app.config import settings
from app.utils.clock import naive_utcnow


async def fetch_adzuna_jobs() -> List[Dict[str, Any]]:
    if not settings.ADZUNA_APP_ID or not settings.ADZUNA_API_KEY:
        return []
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://api.adzuna.com/v1/api/jobs/gb/search/1",
                params={
                    "app_id": settings.ADZUNA_APP_ID,
                    "app_key": settings.ADZUNA_API_KEY,
                    "what": "graduate software engineer",
                    "results_per_page": 50,
                },
                timeout=30.0,
            )
            response.raise_for_status()
            data = response.json()
            return [
                {
                    "company": r.get("company", {}).get("display_name", "Unknown"),
                    "role": r.get("title", ""),
                    "source": "adzuna",
                    "date_applied": naive_utcnow(),
                    "status": "active",
                }
                for r in data.get("results", [])
            ]
    except Exception as e:
        print(f"Error fetching Adzuna jobs: {e}")
        return []


async def fetch_reed_jobs() -> List[Dict[str, Any]]:
    if not settings.REED_API_KEY:
        return []
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://www.reed.co.uk/api/1/search",
                params={"keywords": "graduate software engineer"},
                headers={"Authorization": f"Basic {settings.REED_API_KEY}"},
                timeout=30.0,
            )
            response.raise_for_status()
            data = response.json()
            return [
                {
                    "company": r.get("employerName", "Unknown"),
                    "role": r.get("jobTitle", ""),
                    "source": "reed",
                    "date_applied": naive_utcnow(),
                    "status": "active",
                }
                for r in data.get("results", [])
            ]
    except Exception as e:
        print(f"Error fetching Reed jobs: {e}")
        return []


async def fetch_all_jobs() -> List[Dict[str, Any]]:
    jobs = []
    jobs.extend(await fetch_adzuna_jobs())
    jobs.extend(await fetch_reed_jobs())
    return jobs