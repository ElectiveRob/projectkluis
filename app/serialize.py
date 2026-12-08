from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from . import logic
from .models import Project, Quote
from .schemas import ProjectOut, ProjectSummaryOut, QuoteOut


def load_all_projects(db: Session) -> list[Project]:
    stmt = select(Project).options(
        selectinload(Project.quotes),
        selectinload(Project.pros_cons),
        selectinload(Project.sustainability),
        selectinload(Project.created_by),
        selectinload(Project.updated_by),
    )
    return list(db.scalars(stmt))


def priority_ranks(projects: list[Project]) -> dict[int, int]:
    return {p.id: i + 1 for i, p in enumerate(sorted(projects, key=logic.priority_key))}


def quote_out(q: Quote) -> QuoteOut:
    out = QuoteOut.model_validate(q)
    if q.attachment_path:
        out.attachment_url = f"/api/v1/projects/{q.project_id}/quotes/{q.id}/attachment"
    out.expired = bool(q.valid_until and q.valid_until < date.today())
    return out


def _common(p: Project, rank: int) -> dict:
    pb = logic.payback(p)
    return dict(
        id=p.id,
        title=p.title,
        category=p.category,
        description=p.description,
        status=p.status,
        urgency=p.urgency,
        value_score=p.value_score,
        target_date=p.target_date,
        target_note=p.target_note,
        cost_min_cents=p.cost_min_cents,
        cost_max_cents=p.cost_max_cents,
        link=p.link,
        created_at=p.created_at,
        updated_at=p.updated_at,
        created_by=p.created_by.name if p.created_by else None,
        updated_by=p.updated_by.name if p.updated_by else None,
        expected_cost=logic.expected_cost(p),
        quote_count=len(p.quotes),
        pro_count=sum(1 for x in p.pros_cons if x.kind == "pro"),
        con_count=sum(1 for x in p.pros_cons if x.kind == "con"),
        pro_con_balance=logic.pro_con_balance(p),
        payback_years=pb["payback_years"] if pb else None,
        priority_rank=rank,
    )


def project_summary(p: Project, rank: int) -> ProjectSummaryOut:
    return ProjectSummaryOut(**_common(p, rank))


def project_full(p: Project, rank: int) -> ProjectOut:
    return ProjectOut(
        **_common(p, rank),
        quotes=[quote_out(q) for q in p.quotes],
        pros_cons=p.pros_cons,
        sustainability=p.sustainability,
        payback=logic.payback(p),
    )
