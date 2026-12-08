import uuid
from enum import Enum
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from .. import config, logic
from ..auth import current_user
from ..db import get_db
from ..models import ProCon, Project, Quote, Sustainability, User, utcnow
from ..schemas import (
    Category,
    ProConCreate,
    ProConOut,
    ProConUpdate,
    ProjectCreate,
    ProjectOut,
    ProjectSummaryOut,
    ProjectUpdate,
    QuoteCreate,
    QuoteOut,
    QuoteUpdate,
    Status,
    SustainabilityIn,
    SustainabilityOut,
    Urgency,
)
from ..serialize import load_all_projects, priority_ranks, project_full, project_summary, quote_out

router = APIRouter(prefix="/api/v1/projects", tags=["projects"], dependencies=[Depends(current_user)])

ALLOWED_UPLOAD_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/webp", "image/heic"}


class SortBy(str, Enum):
    priority = "priority"
    status = "status"
    date = "date"
    cost = "cost"
    updated = "updated"


def _get_project(db: Session, project_id: int) -> Project:
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project niet gevonden")
    return p


def _full(db: Session, project_id: int) -> ProjectOut:
    db.expire_all()
    projects = load_all_projects(db)
    ranks = priority_ranks(projects)
    p = next((x for x in projects if x.id == project_id), None)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project niet gevonden")
    return project_full(p, ranks[p.id])


def _touch(p: Project, user: User) -> None:
    p.updated_by_id = user.id
    p.updated_at = utcnow()


def _check_cost_range(lo: int | None, hi: int | None) -> None:
    if lo is not None and hi is not None and lo > hi:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "cost_min_cents mag niet hoger zijn dan cost_max_cents")


# ---------- Projecten ----------


@router.get(
    "",
    response_model=list[ProjectSummaryOut],
    summary="Projecten zoeken en sorteren",
    description="Standaard gesorteerd op prioriteit: open projecten eerst, dan urgentie (must > soon > wish), dan waarde (hoog eerst), dan gewenste datum.",
)
def list_projects(
    db: Session = Depends(get_db),
    sort: SortBy = Query(SortBy.priority, description="Sortering: priority, status, date, cost (hoogste eerst) of updated (recentst eerst)."),
    category: Category | None = Query(None, description="Alleen deze categorie."),
    status_: list[Status] | None = Query(None, alias="status", description="Alleen deze status(sen). Mag vaker meegegeven worden."),
    urgency: Urgency | None = Query(None, description="Alleen deze urgentie."),
    open_only: bool = Query(False, description="True = verberg projecten met status done of dropped."),
    q: str | None = Query(None, description="Zoek in titel en omschrijving."),
):
    projects = load_all_projects(db)
    ranks = priority_ranks(projects)
    if category:
        projects = [p for p in projects if p.category == category.value]
    if status_:
        wanted = {s.value for s in status_}
        projects = [p for p in projects if p.status in wanted]
    if urgency:
        projects = [p for p in projects if p.urgency == urgency.value]
    if open_only:
        projects = [p for p in projects if p.status not in logic.CLOSED_STATUSES]
    if q:
        ql = q.lower()
        projects = [p for p in projects if ql in p.title.lower() or ql in (p.description or "").lower()]

    if sort == SortBy.priority:
        projects.sort(key=logic.priority_key)
    elif sort == SortBy.status:
        projects.sort(key=lambda p: (logic.STATUS_ORDER.index(p.status), logic.priority_key(p)))
    elif sort == SortBy.date:
        projects.sort(key=lambda p: (p.target_date is None, p.target_date or 0, logic.priority_key(p)))
    elif sort == SortBy.cost:
        projects.sort(key=lambda p: -(logic.expected_cost(p)["max_cents"] or -1))
    elif sort == SortBy.updated:
        projects.sort(key=lambda p: p.updated_at, reverse=True)
    return [project_summary(p, ranks[p.id]) for p in projects]


@router.post("", response_model=ProjectOut, status_code=201, summary="Project aanmaken")
def create_project(body: ProjectCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _check_cost_range(body.cost_min_cents, body.cost_max_cents)
    data = body.model_dump(exclude={"sustainability"})
    data = {k: (v.value if isinstance(v, Enum) else v) for k, v in data.items()}
    p = Project(**data, created_by_id=user.id, updated_by_id=user.id)
    if body.sustainability is not None:
        p.sustainability = Sustainability(**body.sustainability.model_dump())
    db.add(p)
    db.commit()
    return _full(db, p.id)


@router.get("/{project_id}", response_model=ProjectOut, summary="Eén project met offertes, punten en terugverdientijd")
def get_project(project_id: int, db: Session = Depends(get_db)):
    return _full(db, project_id)


@router.patch("/{project_id}", response_model=ProjectOut, summary="Project wijzigen (alleen meegestuurde velden)")
def update_project(
    project_id: int, body: ProjectUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    p = _get_project(db, project_id)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        if v is None and k not in ("target_date", "cost_min_cents", "cost_max_cents"):
            continue
        setattr(p, k, v.value if isinstance(v, Enum) else v)
    _check_cost_range(p.cost_min_cents, p.cost_max_cents)
    _touch(p, user)
    db.commit()
    return _full(db, project_id)


@router.delete("/{project_id}", status_code=204, summary="Project verwijderen (inclusief offertes en bijlagen)")
def delete_project(project_id: int, db: Session = Depends(get_db)):
    p = _get_project(db, project_id)
    for q in p.quotes:
        _remove_file(q)
    db.delete(p)
    db.commit()


# ---------- Offertes ----------


def _get_quote(db: Session, project_id: int, quote_id: int) -> Quote:
    q = db.get(Quote, quote_id)
    if q is None or q.project_id != project_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Offerte niet gevonden")
    return q


def _unchoose_others(p: Project, keep_id: int | None) -> None:
    for other in p.quotes:
        if other.id != keep_id:
            other.chosen = False


@router.post("/{project_id}/quotes", response_model=QuoteOut, status_code=201, summary="Offerte toevoegen")
def add_quote(project_id: int, body: QuoteCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _get_project(db, project_id)
    if body.chosen:
        _unchoose_others(p, None)
    q = Quote(project_id=p.id, **body.model_dump())
    db.add(q)
    _touch(p, user)
    db.commit()
    db.refresh(q)
    return quote_out(q)


@router.patch("/{project_id}/quotes/{quote_id}", response_model=QuoteOut, summary="Offerte wijzigen of als gekozen markeren")
def update_quote(
    project_id: int,
    quote_id: int,
    body: QuoteUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    q = _get_quote(db, project_id, quote_id)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        if v is None and k not in ("quote_date", "valid_until"):
            continue
        setattr(q, k, v)
    if changes.get("chosen"):
        _unchoose_others(q.project, q.id)
    _touch(q.project, user)
    db.commit()
    db.refresh(q)
    return quote_out(q)


@router.delete("/{project_id}/quotes/{quote_id}", status_code=204, summary="Offerte verwijderen")
def delete_quote(project_id: int, quote_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = _get_quote(db, project_id, quote_id)
    _remove_file(q)
    _touch(q.project, user)
    db.delete(q)
    db.commit()


def _remove_file(q: Quote) -> None:
    if q.attachment_path:
        (config.UPLOAD_DIR / q.attachment_path).unlink(missing_ok=True)


@router.put(
    "/{project_id}/quotes/{quote_id}/attachment",
    response_model=QuoteOut,
    summary="Bijlage (PDF of foto) uploaden bij een offerte",
    description="Multipart upload met veld `file`. Vervangt een eventuele bestaande bijlage.",
)
async def upload_attachment(
    project_id: int,
    quote_id: int,
    file: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    q = _get_quote(db, project_id, quote_id)
    ctype = (file.content_type or "").lower()
    if ctype not in ALLOWED_UPLOAD_TYPES:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Alleen PDF of afbeeldingen toegestaan")
    data = await file.read(config.MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, f"Bestand is groter dan {config.MAX_UPLOAD_MB} MB")
    _remove_file(q)
    ext = Path(file.filename or "").suffix.lower()[:10]
    stored = f"{uuid.uuid4().hex}{ext}"
    (config.UPLOAD_DIR / stored).write_bytes(data)
    q.attachment_path = stored
    q.attachment_name = Path(file.filename or "bijlage").name[:255]
    q.attachment_type = ctype
    _touch(q.project, user)
    db.commit()
    db.refresh(q)
    return quote_out(q)


@router.get("/{project_id}/quotes/{quote_id}/attachment", summary="Bijlage downloaden", response_class=FileResponse)
def download_attachment(project_id: int, quote_id: int, db: Session = Depends(get_db)):
    q = _get_quote(db, project_id, quote_id)
    if not q.attachment_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Geen bijlage")
    path = config.UPLOAD_DIR / q.attachment_path
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bestand ontbreekt")
    return FileResponse(path, media_type=q.attachment_type, filename=q.attachment_name)


@router.delete("/{project_id}/quotes/{quote_id}/attachment", status_code=204, summary="Bijlage verwijderen")
def delete_attachment(project_id: int, quote_id: int, db: Session = Depends(get_db)):
    q = _get_quote(db, project_id, quote_id)
    _remove_file(q)
    q.attachment_path = q.attachment_name = q.attachment_type = None
    db.commit()


# ---------- Plus- en minpunten ----------


def _get_procon(db: Session, project_id: int, item_id: int) -> ProCon:
    pc = db.get(ProCon, item_id)
    if pc is None or pc.project_id != project_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Punt niet gevonden")
    return pc


@router.post("/{project_id}/pros-cons", response_model=ProConOut, status_code=201, summary="Plus- of minpunt toevoegen")
def add_procon(project_id: int, body: ProConCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _get_project(db, project_id)
    pc = ProCon(project_id=p.id, kind=body.kind.value, text=body.text, weight=body.weight)
    db.add(pc)
    _touch(p, user)
    db.commit()
    db.refresh(pc)
    return pc


@router.patch("/{project_id}/pros-cons/{item_id}", response_model=ProConOut, summary="Plus- of minpunt wijzigen")
def update_procon(
    project_id: int, item_id: int, body: ProConUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    pc = _get_procon(db, project_id, item_id)
    for k, v in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(pc, k, v.value if isinstance(v, Enum) else v)
    _touch(pc.project, user)
    db.commit()
    db.refresh(pc)
    return pc


@router.delete("/{project_id}/pros-cons/{item_id}", status_code=204, summary="Plus- of minpunt verwijderen")
def delete_procon(project_id: int, item_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    pc = _get_procon(db, project_id, item_id)
    _touch(pc.project, user)
    db.delete(pc)
    db.commit()


# ---------- Duurzaamheid ----------


@router.put(
    "/{project_id}/sustainability",
    response_model=SustainabilityOut,
    summary="Duurzaamheidsgegevens instellen (terugverdientijd)",
    description="Maakt of vervangt de gegevens. De berekende terugverdientijd staat daarna in `payback` van het project.",
)
def put_sustainability(
    project_id: int, body: SustainabilityIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    p = _get_project(db, project_id)
    if p.sustainability is None:
        p.sustainability = Sustainability(**body.model_dump())
    else:
        for k, v in body.model_dump().items():
            setattr(p.sustainability, k, v)
    _touch(p, user)
    db.commit()
    return p.sustainability


@router.delete("/{project_id}/sustainability", status_code=204, summary="Duurzaamheidsgegevens verwijderen")
def delete_sustainability(project_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _get_project(db, project_id)
    if p.sustainability is not None:
        db.delete(p.sustainability)
        _touch(p, user)
        db.commit()
