"""Beheer vanaf de commandline.

    python -m app.cli list-users
    python -m app.cli create-user "Naam" email@example.com
    python -m app.cli reset-password email@example.com
"""
import getpass
import sys

from sqlalchemy import select

from .auth import hash_password
from .db import SessionLocal, init_db
from .models import User


def _password() -> str:
    pw = getpass.getpass("Nieuw wachtwoord (min. 8 tekens): ")
    if len(pw) < 8:
        sys.exit("Wachtwoord is te kort")
    if getpass.getpass("Nog een keer: ") != pw:
        sys.exit("Wachtwoorden komen niet overeen")
    return pw


def main(argv: list[str]) -> None:
    init_db()
    db = SessionLocal()
    cmd = argv[0] if argv else ""
    if cmd == "list-users":
        for u in db.scalars(select(User).order_by(User.id)):
            print(f"{u.id}\t{u.name}\t{u.email}")
    elif cmd == "create-user" and len(argv) == 3:
        db.add(User(name=argv[1], email=argv[2].lower(), password_hash=hash_password(_password())))
        db.commit()
        print("Gebruiker aangemaakt")
    elif cmd == "reset-password" and len(argv) == 2:
        u = db.scalar(select(User).where(User.email == argv[1].lower()))
        if u is None:
            sys.exit("Gebruiker niet gevonden")
        u.password_hash = hash_password(_password())
        # Log overal uit
        for t in list(u.tokens):
            if t.kind == "session":
                db.delete(t)
        db.commit()
        print("Wachtwoord gewijzigd")
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
