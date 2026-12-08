from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .db import init_db
from .routers import auth, projects, summary, tokens, users

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

DESCRIPTION = """
API van **Projectkluis**: een gedeelde lijst van grote uitgaven (auto, huis, verduurzaming) met
prioriteit, kostenraming, offertes, plus- en minpunten en terugverdientijd.

De web-app gebruikt precies deze API, dus alles wat in de app kan, kan ook via de API.

### Authenticatie
Maak in de app onder **Instellingen → API-tokens** een persoonlijk token aan en stuur het mee als
`Authorization: Bearer pk_...`. Tokens zijn per stuk in te trekken.

### Conventies
* Bedragen zijn **hele eurocenten** (`*_cents`), bijv. `650000` = € 6.500,00.
* Datums zijn `YYYY-MM-DD`.
* `PATCH` wijzigt alleen de meegestuurde velden.
* Prioriteit = urgentie (`must` > `soon` > `wish`), dan waarde (1-5, hoog eerst), dan gewenste datum.
* Terugverdientijd in jaren = (investering − subsidie) / besparing per jaar.

### Handig voor een agent
Begin met `GET /api/v1/summary` voor het overzicht en `GET /api/v1/projects` voor de lijst.
"""


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Projectkluis API",
    version="0.1.0",
    description=DESCRIPTION,
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

for r in (auth.router, users.router, tokens.router, projects.router, summary.router):
    app.include_router(r)


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"ok": True}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(STATIC_DIR / "manifest.webmanifest", media_type="application/manifest+json")
