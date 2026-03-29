from pathlib import Path
from uuid import uuid4
import json
import hashlib
import re

from flask import Blueprint, current_app, flash, redirect, render_template, request, send_file, url_for
from werkzeug.exceptions import RequestEntityTooLarge

from plagiarism_system.services.extraction_service import ExtractionService
from plagiarism_system.services.report_service import ReportService
from plagiarism_system.services.similarity_service import SimilarityService
from plagiarism_system.services.solr_service import SolrService
from plagiarism_system.services.upload_service import UploadService

web_bp = Blueprint("web", __name__)


def _scalar(value, default: str = "") -> str:
    if isinstance(value, list):
        return str(value[0]) if value else default
    if value is None or value == "":
        return default
    return str(value)


def _is_unknown(value: str) -> bool:
    normalized = value.strip().lower()
    return normalized in {"", "unknown", "inconnu", "unkn", "n/a", "na"}


def _infer_author_from_filename(file_stem: str) -> str:
    tokens = re.findall(r"[A-Za-z]{3,}", file_stem)
    if not tokens:
        return "inconnu"

    skip = {
        "rapport",
        "pfe",
        "title",
        "projet",
        "memoire",
        "etude",
        "conception",
        "developpement",
        "application",
        "mobile",
        "web",
        "version",
        "final",
        "compressed",
        "doc",
        "pdf",
        "docx",
        "xlsx",
    }

    candidate = [token for token in tokens if token.lower() not in skip]
    if len(candidate) >= 2:
        return f"{candidate[0].capitalize()} {candidate[1].capitalize()}"
    if len(candidate) == 1:
        return candidate[0].capitalize()
    return "inconnu"


def _index_saved_file(solr: SolrService, saved_file: Path) -> bool:
    extracted = ExtractionService.extract_text_and_metadata(saved_file)
    content = extracted.get("content", "").strip()

    if not content:
        return False

    clean_stem = re.sub(r"^[a-f0-9]{32}_", "", saved_file.stem, flags=re.IGNORECASE)
    title_value = extracted.get("title", "").strip() or clean_stem
    extracted_author = extracted.get("author", "").strip()
    author_value = extracted_author if not _is_unknown(extracted_author) else _infer_author_from_filename(clean_stem)
    year_value = extracted.get("year", "").strip() or "inconnu"

    stable_id = hashlib.sha1(saved_file.name.encode("utf-8")).hexdigest()
    solr.index_document(
        {
            "id": f"upload_{stable_id}",
            "title": title_value,
            "author": author_value,
            "content": content,
            "filetype": saved_file.suffix.replace(".", "").upper(),
            "year": year_value,
        }
    )
    return True


@web_bp.app_errorhandler(RequestEntityTooLarge)
def handle_request_entity_too_large(_error):
    max_size_mb = int(current_app.config["MAX_CONTENT_LENGTH"] / (1024 * 1024))
    flash(
        f"Le lot est trop volumineux. La taille maximale de la requete est {max_size_mb} MB. "
        "Divisez les fichiers en lots plus petits puis reessayez.",
        "error",
    )
    return redirect(url_for("web.home"))


@web_bp.get("/")
def home():
    return render_template("index.html")


@web_bp.get("/search")
def search_documents():
    query = request.args.get("q", "").strip()
    field = request.args.get("field", "multi").strip().lower()
    filetype_filter = request.args.get("filetype", "").strip().upper()
    year_filter = request.args.get("year", "").strip()

    if field not in {"multi", "title", "author", "content"}:
        field = "multi"

    solr = SolrService(current_app.config["SOLR_URL"], current_app.config["SOLR_CORE"])
    raw_results, facets = solr.search_documents(
        query=query,
        field=field,
        filetype=filetype_filter or None,
        year=year_filter or None,
    )

    results = []
    for doc in raw_results:
        try:
            score = float(doc.get("score", 0.0))
        except (TypeError, ValueError):
            score = 0.0

        results.append(
            {
                "id": _scalar(doc.get("id"), "n/a"),
                "title": _scalar(doc.get("title"), "Sans titre"),
                "author": _scalar(doc.get("author"), "inconnu"),
                "filetype": _scalar(doc.get("filetype"), "inconnu"),
                "year": _scalar(doc.get("year"), "inconnu"),
                "score": round(score, 4),
            }
        )

    return render_template(
        "search_results.html",
        query=query,
        field=field,
        filetype_filter=filetype_filter,
        year_filter=year_filter,
        results=results,
        facets=facets,
    )


@web_bp.post("/analyze")
def analyze_document():
    file = request.files.get("report_file")

    if file is None or not file.filename:
        flash("Veuillez selectionner un fichier.", "error")
        return redirect(url_for("web.home"))

    upload_folder = Path(current_app.config["UPLOAD_FOLDER"])
    allowed_extensions = set(current_app.config["ALLOWED_EXTENSIONS"])

    try:
        saved_file = UploadService.save_uploaded_file(file, upload_folder, allowed_extensions)
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("web.home"))

    extracted = ExtractionService.extract_text_and_metadata(saved_file)
    clean_stem = re.sub(r"^[a-f0-9]{32}_", "", saved_file.stem, flags=re.IGNORECASE)
    title_value = extracted.get("title", "").strip() or clean_stem
    extracted_author = extracted.get("author", "").strip()
    author_value = extracted_author if not _is_unknown(extracted_author) else _infer_author_from_filename(clean_stem)
    year_value = extracted.get("year", "").strip() or "inconnu"
    sentences = SimilarityService.split_into_sentences(extracted["content"])

    solr = SolrService(current_app.config["SOLR_URL"], current_app.config["SOLR_CORE"])

    document_id = uuid4().hex

    sentence_hits = [solr.search_sentence_matches(sentence) for sentence in sentences]
    similarity, matches = SimilarityService.aggregate_similarity(sentence_hits)
    facets = solr.facet_counts()

    solr.index_document(
        {
            "id": document_id,
            "title": title_value,
            "author": author_value,
            "content": extracted["content"],
            "filetype": saved_file.suffix.replace(".", "").upper(),
            "year": year_value,
        }
    )

    word_count = len(extracted["content"].split()) if extracted["content"] else 0

    payload = {
        "document_id": document_id,
        "filename": saved_file.name,
        "author": author_value,
        "word_count": word_count,
        "similarity": similarity,
        "matches": matches,
    }

    return render_template("results.html", analysis=payload, facets=facets)


@web_bp.post("/report")
def generate_report():
    document_id = request.form.get("document_id", "")
    filename = request.form.get("filename", "inconnu")
    author = request.form.get("author", "inconnu")
    word_count_raw = request.form.get("word_count", "0")
    similarity_raw = request.form.get("similarity", "0")
    matches_json = request.form.get("matches_json", "[]")

    try:
        word_count = int(word_count_raw)
    except ValueError:
        word_count = 0

    try:
        similarity = float(similarity_raw)
    except ValueError:
        similarity = 0.0

    try:
        matches = json.loads(matches_json)
    except json.JSONDecodeError:
        matches = []

    if not isinstance(matches, list):
        matches = []

    payload = {
        "document_id": document_id,
        "filename": filename,
        "author": author,
        "word_count": word_count,
        "similarity": similarity,
        "matches": matches,
    }

    report_dir = Path(current_app.config["GENERATED_REPORTS_FOLDER"])
    report_path = report_dir / f"report_{document_id or uuid4().hex}.pdf"

    ReportService.generate_pdf_report(report_path, payload)
    return send_file(report_path, as_attachment=True)


@web_bp.post("/reference-upload")
def upload_reference_corpus():
    files = [f for f in request.files.getlist("reference_files") if f and f.filename]

    if not files:
        flash("Veuillez selectionner un ou plusieurs fichiers pour le corpus de reference.", "error")
        return redirect(url_for("web.home"))

    upload_folder = Path(current_app.config["UPLOAD_FOLDER"])
    allowed_extensions = set(current_app.config["ALLOWED_EXTENSIONS"])
    solr = SolrService(current_app.config["SOLR_URL"], current_app.config["SOLR_CORE"])

    indexed_count = 0
    skipped_count = 0

    for file in files:
        try:
            saved_file = UploadService.save_uploaded_file(file, upload_folder, allowed_extensions)
        except ValueError:
            skipped_count += 1
            continue

        if _index_saved_file(solr, saved_file):
            indexed_count += 1
        else:
            skipped_count += 1

    if indexed_count:
        flash(f"{indexed_count} document(s) de reference ont ete indexes.", "info")

    if skipped_count:
        flash(f"{skipped_count} fichier(s) ignores (type non supporte ou texte extrait vide).", "error")

    return redirect(url_for("web.home"))


@web_bp.post("/reindex-uploads")
def reindex_existing_uploads():
    upload_folder = Path(current_app.config["UPLOAD_FOLDER"])
    allowed_extensions = set(current_app.config["ALLOWED_EXTENSIONS"])
    solr = SolrService(current_app.config["SOLR_URL"], current_app.config["SOLR_CORE"])

    if not upload_folder.exists():
        flash("Le dossier uploads n'existe pas encore.", "error")
        return redirect(url_for("web.home"))

    indexed_count = 0
    skipped_count = 0

    for file_path in upload_folder.iterdir():
        if not file_path.is_file():
            continue

        extension = file_path.suffix.replace(".", "").lower()
        if extension not in allowed_extensions:
            skipped_count += 1
            continue

        if _index_saved_file(solr, file_path):
            indexed_count += 1
        else:
            skipped_count += 1

    if indexed_count:
        flash(f"{indexed_count} fichier(s) existants ont ete reindexes.", "info")
    else:
        flash("Aucun fichier eligible n'a ete reindexe.", "error")

    if skipped_count:
        flash(f"{skipped_count} fichier(s) ignores pendant la reindexation.", "error")

    return redirect(url_for("web.home"))
