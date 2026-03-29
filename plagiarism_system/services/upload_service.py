from pathlib import Path
from uuid import uuid4

from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename


class UploadService:
    @staticmethod
    def allowed_file(filename: str, allowed_extensions: set[str]) -> bool:
        if "." not in filename:
            return False
        extension = filename.rsplit(".", 1)[1].lower()
        return extension in allowed_extensions

    @staticmethod
    def save_uploaded_file(
        file: FileStorage,
        upload_folder: Path,
        allowed_extensions: set[str],
    ) -> Path:
        if not file.filename:
            raise ValueError("Nom de fichier manquant.")

        if not UploadService.allowed_file(file.filename, allowed_extensions):
            raise ValueError("Type de fichier non supporte. Seuls PDF, DOCX et XLSX sont autorises.")

        safe_name = secure_filename(file.filename)
        unique_name = f"{uuid4().hex}_{safe_name}"
        destination = upload_folder / unique_name
        file.save(destination)
        return destination
