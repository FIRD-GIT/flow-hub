"""Cycle 4 / 11 smoke test: fresh DB init, CRUD, duplicate guard, restart preservation."""
import asyncio
import sys

import httpx

sys.path.insert(0, ".")
from app.main import app  # noqa: E402


async def exercise(client):
    r = await client.get("/api")
    print("GET /api ->", r.status_code)
    h = await client.get("/api/health/")
    print("GET /api/health ->", h.status_code, len(h.json()))
    jc = await client.post(
        "/api/jobs",
        json={"company": "Smoke Co", "role": "Engineer", "source": "manual"},
    )
    print("POST /api/jobs ->", jc.status_code)
    jl = await client.get("/api/jobs")
    print("GET /api/jobs ->", jl.status_code, len(jl.json()))
    sc = await client.post(
        "/api/trading/signals",
        json={
            "symbol": "BTCUSD",
            "signal_type": "long",
            "entry": 60000.0,
            "stop_loss": 59000.0,
            "take_profit": 62000.0,
            "confidence": 0.4,
            "timestamp": "2026-09-11T00:00:00",
            "outcome": "pending",
        },
    )
    print("POST /api/trading/signals ->", sc.status_code)
    sl = await client.get("/api/trading/signals")
    print("GET /api/trading/signals ->", sl.status_code, len(sl.json()))
    sc2 = await client.post(
        "/api/trading/signals",
        json={
            "symbol": "BTCUSD",
            "signal_type": "long",
            "entry": 60000.0,
            "stop_loss": 59000.0,
            "take_profit": 62000.0,
            "confidence": 0.4,
            "timestamp": "2026-09-11T00:00:00",
            "outcome": "pending",
        },
    )
    print("duplicate signal ->", sc2.status_code)
    perf = await client.get("/api/trading/performance-summary")
    body = perf.json()
    print("performance-summary ->", perf.status_code, "total_signals:", body.get("total_signals"))


async def main():
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            await exercise(client)
            print("--- RESTART (new lifespan over same DB) ---")
            # Simulate process restart by re-entering a fresh lifespan over the same file.
            async with app.router.lifespan_context(app):
                transport2 = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport2, base_url="http://test") as client2:
                    jl = (await client2.get("/api/jobs")).json()
                    sl = (await client2.get("/api/trading/signals")).json()
                    print("jobs after restart:", len(jl), "| signals after restart:", len(sl))


if __name__ == "__main__":
    asyncio.run(main())