from collections.abc import Iterator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from . import config


class Base(DeclarativeBase):
    pass


def _make_engine(url: str):
    kwargs = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    eng = create_engine(url, **kwargs)
    if url.startswith("sqlite"):

        @event.listens_for(eng, "connect")
        def _pragmas(dbapi_conn, _):  # pragma: no cover - simple setup
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.close()

    return eng


engine = None
SessionLocal = sessionmaker(autoflush=False, expire_on_commit=False)


def init_db(url: str | None = None) -> None:
    """Maak de engine aan en zorg dat alle tabellen bestaan."""
    global engine
    url = url or config.DATABASE_URL
    if url.startswith("sqlite:///"):
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    engine = _make_engine(url)
    SessionLocal.configure(bind=engine)
    from . import models  # noqa: F401  (registreert de tabellen)

    Base.metadata.create_all(engine)
    _migrate(engine)


def _migrate(eng) -> None:
    """Kleine schema-aanpassingen voor bestaande databases."""
    columns = {c["name"] for c in inspect(eng).get_columns("project")}
    if "value_score" in columns:
        # De waarde-score (1-5) is vervallen; prioriteit is nu urgentie en datum.
        with eng.begin() as conn:
            conn.execute(text("ALTER TABLE project DROP COLUMN value_score"))


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
