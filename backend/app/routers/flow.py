"""
FLOW Chat Router (Chief of Staff)
- POST /chat: rule-based intent detection; LLM only for reasoning/explanation
- GET /ai-status: AI provider health (green/yellow/grey)
- GET /history: recent FLOW queries
"""

import logging
import re
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime

from app.database import get_db
from app.models.activity_log import ActivityLog
from app.services import flow_ai

logger = logging.getLogger("flow.chat")

router = APIRouter()


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    user_id: Optional[str] = "default"


class ChatResponse(BaseModel):
    message: str
    data: Optional[dict] = None


# ---------- Rule-based intent detection ----------

INTENT_KEYWORDS = {
    "signals": ["signal", "trade", "trading", "smc", "entry", "long", "short"],
    "jobs": ["job", "jobs", "application", "applications", "applied", "interview", "vacancy", "hiring"],
    "health": ["health", "status", "down", "uptime", "service", "monitor", "green", "red"],
    "portfolio": ["portfolio", "pnl", "profit", "loss", "position", "balance", "equity", "summary"],
    "clipping": ["clip", "render", "publish", "candidate", "transcript", "caption", "vertical", "cinematic", "story", "fast"],
}


def detect_intents(message: str) -> List[str]:
    """Return list of data intents found in the message."""
    msg = message.lower()
    return [intent for intent, words in INTENT_KEYWORDS.items() if any(w in msg for w in words)]


def wants_reasoning(message: str) -> bool:
    """True if the user asks for reasoning/prioritisation/explanation (needs LLM)."""
    msg = message.lower()
    reasoning_words = [
        "why", "explain", "how", "should i", "prioriti", "rank", "compare",
        "what do you think", "advice", "recommend", "analyse", "analyze",
        "thoughts", "opinion", "help me understand", "best",
    ]
    # Boundary-based match so substrings like "show" do not trigger "how".
    return any(re.search(rf"\b{re.escape(word)}\b", msg) for word in reasoning_words)


def fetch_context_data(intents: List[str], db: Session) -> dict:
    """Fetch DB/service data for detected intents — never calls the LLM."""
    data = {}

    if "signals" in intents:
        from app.models.signal import Signal
        signals = db.query(Signal).order_by(Signal.timestamp.desc()).limit(5).all()
        data["signals"] = [
            {
                "symbol": s.symbol, "type": s.signal_type, "entry": s.entry,
                "stop_loss": s.stop_loss, "take_profit": s.take_profit,
                "confidence": s.confidence, "outcome": s.outcome,
                "timestamp": s.timestamp.isoformat() if s.timestamp else None,
            }
            for s in signals
        ]

    if "jobs" in intents:
        from app.models.job import Job
        jobs = db.query(Job).order_by(Job.date_applied.desc()).limit(5).all()
        total = db.query(Job).count()
        active = db.query(Job).filter(Job.status == "active").count()
        rejected = db.query(Job).filter(Job.status == "rejected").count()
        data["jobs"] = {
            "total": total, "active": active, "rejected": rejected,
            "recent": [
                {"company": j.company, "role": j.role, "status": j.status,
                 "source": j.source, "date": j.date_applied.isoformat() if j.date_applied else None}
                for j in jobs
            ],
        }

    if "health" in intents:
        from app.models.health_check import HealthCheck
        checks = db.query(HealthCheck).order_by(HealthCheck.last_check.desc()).limit(10).all()
        data["health"] = [
            {"service": c.service_name, "status": c.status,
             "last_check": c.last_check.isoformat() if c.last_check else None}
            for c in checks
        ]

    if "portfolio" in intents:
        from app.models.trade import Trade
        trades = db.query(Trade).all()
        wins = sum(1 for t in trades if t.outcome == "win")
        losses = sum(1 for t in trades if t.outcome == "loss")
        total_pnl = sum(t.pnl_usd or 0.0 for t in trades)
        data["portfolio"] = {
            "total_trades": len(trades), "wins": wins, "losses": losses,
            "total_pnl_usd": round(total_pnl, 2),
        }


    if "clipping" in intents:
        from app.models.clip_candidate import ClipCandidate
        from app.models.clip_evidence import ClipEvidence
        from app.models.render_output import RenderOutput
        
        # Get recent clipping candidates
        candidates = db.query(ClipCandidate).order_by(ClipCandidate.created_at.desc()).limit(5).all()
        data["clipping"] = {
            "candidates": [
                {
                    "id": c.id,
                    "status": c.status,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                    "description": c.description,
                    "agent": c.agent.name if c.agent else None
                }
                for c in candidates
            ],
            "render_outputs": [
                {
                    "id": ro.id,
                    "candidate_id": ro.candidate_id,
                    "status": ro.status,
                    "style": ro.style,
                    "created_at": ro.created_at.isoformat() if ro.created_at else None,
                    "render_seconds": ro.render_seconds,
                    "error_message": ro.error_message
                }
                for ro in db.query(RenderOutput).filter(RenderOutput.status != "deleted").limit(5).all()
            ]
        }
    return data


def format_templated_reply(intents: List[str], data: dict) -> str:
    """Short templated response for pure data requests — no LLM involved."""
    parts = []
    if "jobs" in intents and "jobs" in data:
        j = data["jobs"]
        parts.append(f"Jobs: {j['total']} tracked ({j['active']} active, {j['rejected']} rejected).")
    if "signals" in intents and "signals" in data:
        parts.append(f"Latest signals: {len(data['signals'])} found." if data["signals"] else "No signals recorded yet.")
    if "portfolio" in intents and "portfolio" in data:
        p = data["portfolio"]
        parts.append(f"Portfolio: {p['total_trades']} trades, PnL ${p['total_pnl_usd']}.")
    if "health" in intents and "health" in data:
        ok = sum(1 for h in data["health"] if h["status"] == "green")
        parts.append(f"Health: {ok}/{len(data['health'])} services green.")
    return " | ".join(parts) if parts else "No matching data found."


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/chat")
async def chat(req: ChatRequest, db: Session = Depends(get_db)):
    """
    FLOW chat. Rule-based intents:
    - Pure data request -> templated reply from the DB (no LLM, ai_summary=None).
    - Reasoning/explanation -> fetch data, then call the LLM with it as context.
    The underlying data is always returned, even if the AI is unavailable.
    """
    message = req.message.strip()
    intents = detect_intents(message)

    # Always gather data from the DB first (never via the LLM)
    data = fetch_context_data(intents, db) if intents else None

    if intents and not wants_reasoning(message):
        # Pure data request -> templated reply, no LLM call
        reply = format_templated_reply(intents, data)
        ai_summary = None
        ai_status = "ok"
        logger.info("chat: data-only reply (intents=%s), LLM skipped", intents)
    else:
        # Reasoning/explanation (or general chat) -> call the LLM with context
        context = data or {"note": "no specific data intent detected"}
        result = await flow_ai.chat(message, context=context)
        ai_status = result.get("ai_status", "unavailable")
        if ai_status == "ok":
            reply = result.get("response", "")
            ai_summary = reply
            logger.info("chat: LLM ok")
        else:
            logger.warning("chat: LLM unavailable (ai_status=%s)", ai_status)
            fallback = format_templated_reply(intents, data) if data else None
            reply = fallback or (
                "AI is unavailable right now. Here is the latest data from the "
                "dashboard endpoints instead."
            )
            ai_summary = None

    log = ActivityLog(
        agent_id=None,
        action="flow_chat",
        details=f"message={message[:200]} | ai_status={ai_status}",
        success=ai_status == "ok",
    )
    db.add(log)
    db.commit()

    return {
        "message": message,
        "intent": ",".join(intents) if intents else "general",
        "data": data,
        "response": reply,
        "ai_summary": ai_summary,
        "ai_status": ai_status,
    }


@router.get("/ai-status")
async def ai_status():
    """
    AI provider health for the Health page:
    - ok             -> green
    - rate_limited / unavailable -> yellow
    - not_configured -> grey (no OpenRouter key)
    """
    return await flow_ai.get_ai_status()


@router.get("/history")
async def get_flow_history(limit: int = 50, db: Session = Depends(get_db)):
    """Recent FLOW chat activity."""
    logs = (
        db.query(ActivityLog)
        .filter(ActivityLog.action == "flow_chat")
        .order_by(ActivityLog.timestamp.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": log.id,
            "details": log.details,
            "success": log.success,
            "timestamp": log.timestamp.isoformat() if log.timestamp else None,
        }
        for log in logs
    ]
