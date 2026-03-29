import os
from pathlib import Path


class Config:
    BASE_DIR = Path(__file__).resolve().parent.parent
    UPLOAD_FOLDER = BASE_DIR / "uploads"
    GENERATED_REPORTS_FOLDER = BASE_DIR / "generated_reports"

    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH_MB", "200")) * 1024 * 1024
    SECRET_KEY = "change-this-in-production"

    ALLOWED_EXTENSIONS = {"pdf", "docx", "xlsx"}

    SOLR_URL = "http://localhost:8983/solr"
    SOLR_CORE = "reports"

    @classmethod
    def ensure_directories(cls) -> None:
        cls.UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
        cls.GENERATED_REPORTS_FOLDER.mkdir(parents=True, exist_ok=True)
