from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import logic
from ..auth import current_user
from ..db import get_db
from ..models import User
from ..schemas import SummaryOut, UserOut
from ..serialize import load_all_projects, priority_ranks, project_full, project_summary

router = APIRouter(prefix="/api/v1", tags=["summary"], dependencies=[Depends(current_user)])


@router.get(
    "/summary",
    response_model=SummaryOut,
    summary="Overzicht: geplande uitgaven per jaar en de top-prioriteiten",
    description=(
        "Telt alle open projecten (niet `done` of `dropped`). Het jaar komt uit `target_date`; projecten zonder datum "
        "staan onder `year: null`. Kosten volgen `expected_cost` (gekozen offerte, anders raming, anders offertes)."
    ),
)
def summary(db: Session = Depends(get_db)):
    projects = load_all_projects(db)
    ranks = priority_ranks(projects)
    open_projects = sorted((p for p in projects if p.status not in logic.CLOSED_STATUSES), key=logic.priority_key)

    years: dict[int | None, dict] = {}
    for p in open_projects:
        y = p.target_date.year if p.target_date else None
        bucket = years.setdefault(
            y,
            {
                "year": y,
                **{k: {"min_cents": 0, "max_cents": 0, "count": 0} for k in ("must", "soon", "wish", "total")},
                "unknown_cost_count": 0,
            },
        )
        cost = logic.expected_cost(p)
        for key in (p.urgency, "total"):
            bucket[key]["count"] += 1
            if cost["min_cents"] is not None:
                bucket[key]["min_cents"] += cost["min_cents"]
                bucket[key]["max_cents"] += cost["max_cents"]
        if cost["min_cents"] is None:
            bucket["unknown_cost_count"] += 1

    by_year = sorted(years.values(), key=lambda b: (b["year"] is None, b["year"] or 0))
    by_status = {s: 0 for s in logic.STATUS_ORDER}
    for p in projects:
        by_status[p.status] = by_status.get(p.status, 0) + 1

    return SummaryOut(
        open_project_count=len(open_projects),
        by_year=by_year,
        by_status=by_status,
        top_priorities=[project_summary(p, ranks[p.id]) for p in open_projects[:10]],
    )


@router.get(
    "/export",
    summary="Alles exporteren als JSON (back-up)",
    description="Geeft alle gebruikers (zonder wachtwoorden) en alle projecten met offertes, punten en duurzaamheid.",
    tags=["export"],
)
def export(db: Session = Depends(get_db)):
    projects = load_all_projects(db)
    ranks = priority_ranks(projects)
    users = list(db.scalars(select(User).order_by(User.id)))
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "format_version": 1,
        "users": [UserOut.model_validate(u).model_dump(mode="json") for u in users],
        "projects": [project_full(p, ranks[p.id]).model_dump(mode="json") for p in sorted(projects, key=lambda p: p.id)],
    }
