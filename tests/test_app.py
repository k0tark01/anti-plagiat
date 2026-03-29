from pathlib import Path

from plagiarism_system import create_app
from plagiarism_system.services.extraction_service import ExtractionService
from plagiarism_system.services.report_service import ReportService


def test_home_route_returns_200():
    app = create_app()
    client = app.test_client()

    response = client.get("/")

    assert response.status_code == 200


def test_reindex_route_redirects_to_home():
    app = create_app()
    client = app.test_client()

    response = client.post("/reindex-uploads", follow_redirects=False)

    assert response.status_code == 302


def test_report_service_generates_pdf(tmp_path: Path):
    output = tmp_path / "report_test.pdf"

    report_path = ReportService.generate_pdf_report(
        output,
        {
            "filename": "sample.pdf",
            "author": "student",
            "similarity": 12.5,
            "matches": [{"title": "Ref A", "id": "1", "matches": 2}],
        },
    )

    assert report_path.exists()
    assert report_path.stat().st_size > 0


def test_extraction_service_extract_year_from_iso_date():
    year = ExtractionService._extract_year("2026-03-29T12:30:00Z")
    assert year == "2026"


def test_extraction_service_pick_first_case_insensitive_and_list_values():
    metadata = {
        "dc:creator": ["Alice"],
        "creation-date": "2024-01-10",
    }

    author = ExtractionService._pick_first(metadata, ExtractionService.AUTHOR_KEYS)
    date = ExtractionService._pick_first(metadata, ExtractionService.DATE_KEYS)

    assert author == "Alice"
    assert date == "2024-01-10"
