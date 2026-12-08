from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import current_user, hash_password
from ..db import get_db
from ..models import User
from ..schemas import UserCreate, UserOut

router = APIRouter(prefix="/api/v1/users", tags=["users"], dependencies=[Depends(current_user)])


@router.get("", response_model=list[UserOut], summary="Alle gebruikers")
def list_users(db: Session = Depends(get_db)):
    return list(db.scalars(select(User).order_by(User.id)))


@router.post("", response_model=UserOut, status_code=201, summary="Gebruiker toevoegen (bijv. je partner)")
def create_user(body: UserCreate, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Dit e-mailadres bestaat al")
    user = User(name=body.name.strip(), email=email, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    return user


@router.delete("/{user_id}", status_code=204, summary="Gebruiker verwijderen")
def delete_user(user_id: int, me: User = Depends(current_user), db: Session = Depends(get_db)):
    if user_id == me.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Je kunt jezelf niet verwijderen")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gebruiker niet gevonden")
    db.delete(user)
    db.commit()
