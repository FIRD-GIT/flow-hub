from difflib import SequenceMatcher

from sqlalchemy.orm import Session

from app.models.candidate_comparison import CandidateComparison
from app.models.candidate_relation import CandidateRelation
from app.models.clip_candidate import ClipCandidate


def run_candidate_intelligence(db: Session) -> int:
    candidates = db.query(ClipCandidate).order_by(ClipCandidate.id.asc()).all()
    version = "candidate-similarity-v1"
    created = 0
    for index, left in enumerate(candidates):
        for right in candidates[index + 1:]:
            if left.asset_id != right.asset_id:
                continue
            overlap = max(0, min(left.end_ms, right.end_ms) - max(left.start_ms, right.start_ms))
            union = max(left.end_ms, right.end_ms) - min(left.start_ms, right.start_ms)
            temporal = overlap / union if union else 0.0
            textual = SequenceMatcher(None, left.reason.lower(), right.reason.lower()).ratio()
            similarity = max(temporal, textual)
            if similarity < 0.65:
                continue
            relation_type = "exact" if temporal >= 0.8 else ("near_duplicate" if similarity >= 0.8 else "related")
            reasons = f"temporal_overlap={temporal:.3f}, text_similarity={textual:.3f}"
            existing = db.query(CandidateRelation).filter(
                CandidateRelation.candidate_a_id == left.id,
                CandidateRelation.candidate_b_id == right.id,
                CandidateRelation.analysis_version == version,
            ).first()
            if existing is None:
                db.add(CandidateRelation(
                    candidate_a_id=left.id,
                    candidate_b_id=right.id,
                    relation_type=relation_type,
                    similarity=round(similarity, 4),
                    reasons=reasons,
                    analysis_version=version,
                ))
                created += 1
    db.commit()
    return created
