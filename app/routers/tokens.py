from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import current_user, issue_token
from ..db import get_db
from ..models import ApiToken, User
from ..schemas import TokenCreate, TokenCreated, TokenOut

router = APIRouter(prefix="/api/v1/tokens", tags=["tokens"])


@router.get("", response_model=list[TokenOut], summary="Mijn persoonlijke API-tokens")
def list_tokens(user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(ApiToken).where(ApiToken.user_id == user.id, ApiToken.kind == "api").order_by(ApiToken.id)
    return list(db.scalars(stmt))


@router.post(
    "",
    response_model=TokenCreated,
    status_code=201,
    summary="Nieuw API-token aanmaken",
    description="Geeft het volledige token één keer terug. Gebruik het als `Authorization: Bearer <token>`.",
)
def create_token(body: TokenCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    tok, raw = issue_token(db, user, body.name.strip(), "api")
    return TokenCreated(**TokenOut.model_validate(tok).model_dump(), token=raw)


@router.delete("/{token_id}", status_code=204, summary="API-token intrekken")
def revoke_token(token_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    tok = db.get(ApiToken, token_id)
    if tok is None or tok.user_id != user.id or tok.kind != "api":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Token niet gevonden")
    db.delete(tok)
    db.commit()
