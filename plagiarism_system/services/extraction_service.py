from pathlib import Path
import importlib
import re
from typing import Any

try:
    from tika import parser
except Exception:  # pragma: no cover - import availability depends on environment.
    parser = None


class ExtractionService:
    AUTHOR_KEYS = (
        "Author",
        "author",
        "dc:creator",
        "creator",
        "meta:author",
        "cp:author",
        "dcterms:creator",
        "pdf:docinfo:creator",
    )

    DATE_KEYS = (
        "Creation-Date",
        "created",
        "date",
        "dcterms:created",
        "meta:creation-date",
        "Last-Modified",
        "modified",
        "dcterms:modified",
        "pdf:docinfo:created",
    )

    TITLE_KEYS = (
        "dc:title",
        "title",
        "pdf:docinfo:title",
    )

    @staticmethod
    def _normalize_value(value: Any) -> str:
        if isinstance(value, list):
            value = value[0] if value else ""
        if value is None:
            return ""
        return str(value).strip()

    @staticmethod
    def _pick_first(metadata: dict[str, Any], keys: tuple[str, ...]) -> str:
        lower_map = {k.lower(): v for k, v in metadata.items()}
        for key in keys:
            if key in metadata:
                normalized = ExtractionService._normalize_value(metadata[key])
                if normalized:
                    return normalized

            lowered = key.lower()
            if lowered in lower_map:
                normalized = ExtractionService._normalize_value(lower_map[lowered])
                if normalized:
                    return normalized
        return ""

    @staticmethod
    def _extract_year(value: str) -> str:
        if not value:
            return "inconnu"
        match = re.search(r"(19|20)\d{2}", value)
        if match:
            return match.group(0)
        return "inconnu"

    @staticmethod
    def _extract_with_library(file_path: Path) -> dict[str, str]:
        suffix = file_path.suffix.lower()

        if suffix == ".pdf":
            return ExtractionService._extract_pdf_metadata(file_path)
        if suffix == ".docx":
            return ExtractionService._extract_docx_metadata(file_path)
        if suffix == ".xlsx":
            return ExtractionService._extract_xlsx_metadata(file_path)
        return {"title": "", "author": "", "year": "inconnu", "content": ""}

    @staticmethod
    def _extract_pdf_metadata(file_path: Path) -> dict[str, str]:
        try:
            pypdf = importlib.import_module("pypdf")
            reader = pypdf.PdfReader(str(file_path))
            meta = reader.metadata or {}

            author = ExtractionService._normalize_value(meta.get("/Author"))
            title = ExtractionService._normalize_value(meta.get("/Title"))
            created = ExtractionService._normalize_value(meta.get("/CreationDate"))
            year = ExtractionService._extract_year(created)
            text = "\n".join((page.extract_text() or "") for page in reader.pages)

            return {"title": title, "author": author, "year": year, "content": text.strip()}
        except Exception:
            return {"title": "", "author": "", "year": "inconnu", "content": ""}

    @staticmethod
    def _extract_docx_metadata(file_path: Path) -> dict[str, str]:
        try:
            docx = importlib.import_module("docx")
            document = docx.Document(str(file_path))
            props = document.core_properties

            title = ExtractionService._normalize_value(props.title)
            author = ExtractionService._normalize_value(props.author)
            created = ExtractionService._normalize_value(props.created)
            year = ExtractionService._extract_year(created)
            text = "\n".join(p.text for p in document.paragraphs if p.text)

            return {"title": title, "author": author, "year": year, "content": text.strip()}
        except Exception:
            return {"title": "", "author": "", "year": "inconnu", "content": ""}

    @staticmethod
    def _extract_xlsx_metadata(file_path: Path) -> dict[str, str]:
        try:
            openpyxl = importlib.import_module("openpyxl")
            workbook = openpyxl.load_workbook(str(file_path), data_only=True, read_only=True)
            props = workbook.properties

            title = ExtractionService._normalize_value(props.title)
            author = ExtractionService._normalize_value(props.creator)
            created = ExtractionService._normalize_value(props.created)
            year = ExtractionService._extract_year(created)

            text_parts: list[str] = []
            for sheet in workbook.worksheets:
                for row in sheet.iter_rows(values_only=True):
                    cells = [str(cell).strip() for cell in row if cell is not None and str(cell).strip()]
                    if cells:
                        text_parts.append(" ".join(cells))

            workbook.close()
            return {"title": title, "author": author, "year": year, "content": "\n".join(text_parts)}
        except Exception:
            return {"title": "", "author": "", "year": "inconnu", "content": ""}

    @staticmethod
    def extract_text_and_metadata(file_path: Path) -> dict:
        tika_content = ""
        tika_metadata: dict[str, Any] = {}

        if parser is not None:
            try:
                parsed = parser.from_file(str(file_path))
                tika_metadata = parsed.get("metadata") or {}
                tika_content = (parsed.get("content") or "").strip()
            except Exception:
                tika_content = ""
                tika_metadata = {}

        library_data = ExtractionService._extract_with_library(file_path)

        title = (
            ExtractionService._pick_first(tika_metadata, ExtractionService.TITLE_KEYS)
            or library_data.get("title", "")
            or file_path.stem
        )
        author = (
            ExtractionService._pick_first(tika_metadata, ExtractionService.AUTHOR_KEYS)
            or library_data.get("author", "")
            or "inconnu"
        )

        tika_date = ExtractionService._pick_first(tika_metadata, ExtractionService.DATE_KEYS)
        year_from_tika = ExtractionService._extract_year(tika_date)
        year_from_library = library_data.get("year", "inconnu")
        year = year_from_tika if year_from_tika != "inconnu" else year_from_library

        content = tika_content or library_data.get("content", "")

        return {
            "content": content,
            "title": title,
            "author": author,
            "year": year if year else "inconnu",
        }
