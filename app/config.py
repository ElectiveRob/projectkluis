"""Instellingen via omgevingsvariabelen."""
import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("PK_DATA_DIR", "./data")).resolve()
DATABASE_URL = os.environ.get("PK_DATABASE_URL", f"sqlite:///{DATA_DIR / 'projectkluis.db'}")
UPLOAD_DIR = DATA_DIR / "uploads"
# Hoe lang een login-sessie in de web-app geldig blijft.
SESSION_DAYS = int(os.environ.get("PK_SESSION_DAYS", "30"))
# Maximale grootte van een bijlage (offerte-PDF) in MB.
MAX_UPLOAD_MB = int(os.environ.get("PK_MAX_UPLOAD_MB", "20"))
