from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BACKEND_DIR / "uploads"
DATABASE_PATH = BACKEND_DIR / "documents.db"

UPLOAD_DIR.mkdir(exist_ok=True)
