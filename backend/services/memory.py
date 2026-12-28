"""Shared cross-session coaching memory helper used by both worker and live WebSocket."""
from __future__ import annotations

from collections import Counter

from sqlalchemy import select

from models.schemas import AnalysisResult, Session


async def fetch_prior_weaknesses(db, owner: str, exclude_session_id: str, limit: int = 5) -> list[str]:
    """Return top 3 recurring weaknesses from the user's most recent completed sessions."""
    stmt = (
        select(AnalysisResult.weaknesses)
        .join(Session, Session.id == AnalysisResult.sessionId)
        .where(Session.userId == owner, Session.id != exclude_session_id)
        .order_by(AnalysisResult.createdAt.desc())
        .limit(limit)
    )
    rows = (await db.scalars(stmt)).all()
    counts: Counter[str] = Counter()
    for weakness_list in rows:
        if isinstance(weakness_list, list):
            for item in weakness_list:
                if isinstance(item, str) and item.strip():
                    counts[item.strip()] += 1
    return [item for item, _ in counts.most_common(3)]
