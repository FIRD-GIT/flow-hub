"""Email classification and job-matching for the Email Updates inbox.

Pure functions only — no DB, no network. Takes email metadata + body excerpt
and returns a (category, proposed_status, confidence, rationale) tuple so it
is trivially testable with fixtures.

Categories: confirmation, assessment, interview, rejection, offer,
            action_required, other.
"""
import logging
import re
from typing import Any, List, Optional, Tuple

from app.models.email_update import EMAIL_CATEGORIES

logger = logging.getLogger("flow.email_updates.classifier")

CONFIDENCE_HIGH = "high"
CONFIDENCE_MEDIUM = "medium"
CONFIDENCE_LOW = "low"

CATEGORY_RULES: List[tuple] = [
    ("confirmation", "applied", [
        "application received", "thank you for applying", "we have received",
        "application submitted", "successfully applied", "confirmation of your application",
        "your application has been received", "acknowledgement", "acknowledgment",
    ]),
    ("assessment", "assessment", [
        "assessment", "online test", "coding challenge", "take-home", "take home",
        "technical test", "aptitude test", "psychometric", "hacker rank", "hackerrank",
        "codility", "test invitation", "skills test",
    ]),
    ("interview", "interview", [
        "interview", "phone screen", "video call", "onsite", "on-site",
        "meet the team", "chat with", "calendar invite", "schedule your interview",
        "book your interview", "availability for an interview",
    ]),
    ("rejection", "rejected", [
        "unfortunately", "not successful", "not be progressing", "not progressing",
        "decided not to", "other candidates", "wish you the best", "regret to",
        "unable to offer", "move forward with",
    ]),
    ("offer", "offer", [
        "pleased to offer", "delighted to offer", "welcome to",
        "formal offer", "offer letter", "contract", "joining details",
    ]),
    ("action_required", None, [
        "action required", "please complete", "please reply", "please confirm",
        "expires", "outstanding", "awaiting your", "please submit",
        "missing", "incomplete",
    ]),
]

CATEGORY_TO_STATUS = {
    "confirmation": "applied",
    "assessment": "assessment",
    "interview": "interview",
    "rejection": "rejected",
    "offer": "offer",
    "action_required": None,
    "other": None,
}


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).lower().strip()


def classify_email(subject: Optional[str], body_excerpt: Optional[str]) -> Tuple[str, Optional[str], str, str]:
    """Classify an email into a category.

    Returns (category, proposed_status, confidence, rationale).
    """
    haystack = _normalize(f"{subject or ''} {body_excerpt or ''}")
    if not haystack:
        return "other", None, CONFIDENCE_LOW, "Empty subject and body."

    for category, _status, phrases in CATEGORY_RULES:
        for phrase in phrases:
            if phrase in haystack:
                proposed = CATEGORY_TO_STATUS[category]
                rationale = f"Matched phrase {phrase!r} -> category {category!r}."
                if proposed:
                    rationale += f" Proposes Job status {proposed!r}."
                return category, proposed, CONFIDENCE_HIGH, rationale

    if any(kw in haystack for kw in ["application", "applied", "role", "position", "hiring"]):
        return "other", None, CONFIDENCE_LOW, "Generic application-related keywords found."

    return "other", None, CONFIDENCE_LOW, "No application-related signals detected."


def match_email_to_job(
    sender: Optional[str],
    subject: Optional[str],
    body_excerpt: Optional[str],
    jobs: List[Any],
) -> Tuple[Optional[int], str, str]:
    """Match an email to a tracked job using explainable confidence.

    Returns (job_id_or_none, confidence, rationale).
    """
    haystack = _normalize(f"{subject or ''} {body_excerpt or ''}")
    sender_domain = _sender_domain(sender)

    best_job_id: Optional[int] = None
    best_score = 0
    best_rationale = ""

    for job in jobs:
        score = 0
        evidence: List[str] = []

        company = _normalize(job.company)
        role = _normalize(job.role)

        if company and company in haystack:
            score += 3
            evidence.append(f"company {job.company!r} in text")
        if role and role in haystack:
            score += 2
            evidence.append(f"role {job.role!r} in text")
        if sender_domain and sender_domain in _normalize(job.company):
            score += 2
            evidence.append(f"sender domain {sender_domain!r} matches company")
        if job.url and _normalize(job.url) in haystack:
            score += 2
            evidence.append("application URL in text")

        if score > best_score:
            best_score = score
            best_job_id = job.id
            best_rationale = "; ".join(evidence) if evidence else "no strong evidence"

    if best_score >= 4:
        return best_job_id, CONFIDENCE_HIGH, best_rationale
    if best_score >= 2:
        return best_job_id, CONFIDENCE_MEDIUM, best_rationale
    if best_score >= 1:
        return best_job_id, CONFIDENCE_LOW, best_rationale
    return None, CONFIDENCE_LOW, "No matching evidence found."


def _sender_domain(sender: Optional[str]) -> Optional[str]:
    if not sender:
        return None
    match = re.search(r"@([\w.\-]+)", sender)
    return match.group(1).lower() if match else None
