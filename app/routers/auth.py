from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import (
    check_rate_limit,
    current_token,
    current_user,
    hash_password,
    issue_token,
    register_failure,
    verify_password,
)
from ..db import get_db
from ..models import ApiToken, User
from ..schemas import LoginIn, LoginOut, PasswordChange, SetupStatus, UserCreate, UserOut

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.get("/setup", response_model=SetupStatus, summary="Is de eerste gebruiker al aangemaakt?")
def setup_status(db: Session = Depends(get_db)):
    return SetupStatus(needs_setup=db.scalar(select(func.count(User.id))) == 0)


@router.post(
    "/setup",
    response_model=LoginOut,
    status_code=201,
    summary="Eerste gebruiker aanmaken",
    description="Werkt alleen zolang er nog geen gebruikers zijn. Daarna voegt een ingelogde gebruiker anderen toe via `/api/v1/users`.",
)
def setup(body: UserCreate, db: Session = Depends(get_db)):
    if db.scalar(select(func.count(User.id))) > 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "Setup is al gedaan")
    user = User(name=body.name.strip(), email=body.email.strip().lower(), password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    tok, raw = issue_token(db, user, "web-app", "session")
    return LoginOut(token=raw, expires_at=tok.expires_at, user=UserOut.model_validate(user))


@router.post("/login", response_model=LoginOut, summary="Inloggen met e-mail en wachtwoord")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    ip = check_rate_limit(request)
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        register_failure(ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail of wachtwoord klopt niet")
    tok, raw = issue_token(db, user, "web-app", "session")
    return LoginOut(token=raw, expires_at=tok.expires_at, user=UserOut.model_validate(user))


@router.post("/logout", status_code=204, summary="Uitloggen (trekt het huidige sessietoken in)")
def logout(tok: ApiToken = Depends(current_token), db: Session = Depends(get_db)):
    if tok.kind == "session":
        db.delete(db.get(ApiToken, tok.id))
        db.commit()


@router.get("/me", response_model=UserOut, summary="Wie ben ik?")
def me(user: User = Depends(current_user)):
    return user


@router.post("/password", status_code=204, summary="Eigen wachtwoord wijzigen")
def change_password(body: PasswordChange, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Huidig wachtwoord klopt niet")
    u = db.get(User, user.id)
    u.password_hash = hash_password(body.new_password)
    db.commit()
