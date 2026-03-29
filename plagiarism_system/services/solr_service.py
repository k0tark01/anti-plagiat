import importlib
import re
from typing import Any


def _load_pysolr_module():
    try:
        return importlib.import_module("pysolr")
    except Exception:  # pragma: no cover - optional in early scaffold stage.
        return None


pysolr = _load_pysolr_module()


class SolrService:
    def __init__(self, solr_url: str, core: str) -> None:
        self.base_url = f"{solr_url.rstrip('/')}/{core}"
        self.client = pysolr.Solr(self.base_url, timeout=10) if pysolr else None

    def index_document(self, doc: dict[str, Any]) -> None:
        if self.client is None:
            return
        self.client.add([doc], commit=True)

    def search_sentence_matches(self, sentence: str, rows: int = 3) -> list[dict[str, Any]]:
        if self.client is None or not sentence.strip():
            return []

        result = self.client.search(
            f'content:"{sentence}"',
            rows=rows,
            **{
                "hl": "true",
                "hl.fl": "content",
                "hl.snippets": 1,
                "hl.fragsize": 200,
                "hl.simple.pre": "",
                "hl.simple.post": "",
            },
        )

        highlights = getattr(result, "highlighting", {}) or {}
        documents: list[dict[str, Any]] = []

        for hit in result:
            hit_dict = dict(hit)
            doc_id = str(hit_dict.get("id", ""))
            highlight_entry = highlights.get(doc_id, {}) if doc_id else {}
            snippet_candidates = highlight_entry.get("content", []) if isinstance(highlight_entry, dict) else []
            snippet = str(snippet_candidates[0]).strip() if snippet_candidates else ""

            if not snippet:
                raw_content = hit_dict.get("content", "")
                if isinstance(raw_content, list):
                    raw_content = raw_content[0] if raw_content else ""
                snippet = str(raw_content).strip()[:200]

            hit_dict["snippet"] = snippet
            hit_dict["matched_sentence"] = sentence
            documents.append(hit_dict)

        return documents

    def facet_counts(self, rows: int = 0) -> dict[str, dict[str, int]]:
        if self.client is None:
            return {"filetype": {}, "year": {}}

        result = self.client.search(
            "*:*",
            rows=rows,
            facet="on",
            facet_field=["filetype", "year"],
        )
        facets = result.facets.get("facet_fields", {})

        return {
            "filetype": self._flatten_solr_facet(facets.get("filetype", [])),
            "year": self._flatten_solr_facet(facets.get("year", [])),
        }

    def search_documents(
        self,
        query: str,
        field: str = "multi",
        filetype: str | None = None,
        year: str | None = None,
        rows: int = 25,
    ) -> tuple[list[dict[str, Any]], dict[str, dict[str, int]]]:
        if self.client is None:
            return [], {"filetype": {}, "year": {}}

        filters: list[str] = []
        if filetype:
            filters.append(f'filetype:"{filetype}"')
        if year:
            filters.append(f'year:"{year}"')

        if not query.strip():
            q = "*:*"
            extra_params: dict[str, Any] = {}
        elif field == "author":
            terms = re.findall(r"[A-Za-z0-9]{2,}", query)
            if terms:
                wildcard_title = " AND ".join(f"title:*{term.upper()}*" for term in terms)
                q = f"(author:({query}) OR ({wildcard_title}))"
                extra_params = {}
            else:
                q = query
                extra_params = {
                    "defType": "edismax",
                    "qf": "author^7 title^1",
                    "mm": "100%",
                }
        elif field == "title":
            q = query
            extra_params = {
                "defType": "edismax",
                "qf": "title^7 content^0.5",
                "mm": "100%",
            }
        elif field == "content":
            q = query
            extra_params = {
                "defType": "edismax",
                "qf": "content^6",
                "mm": "100%",
            }
        else:
            q = query
            extra_params = {"defType": "edismax", "qf": "title^3 author^2 content", "mm": "1"}

        result = self.client.search(
            q,
            rows=rows,
            sort="score desc",
            facet="on",
            facet_field=["filetype", "year"],
            fq=filters,
            **extra_params,
        )

        facets = result.facets.get("facet_fields", {})
        return [dict(hit) for hit in result], {
            "filetype": self._flatten_solr_facet(facets.get("filetype", [])),
            "year": self._flatten_solr_facet(facets.get("year", [])),
        }

    @staticmethod
    def _flatten_solr_facet(raw: list[Any]) -> dict[str, int]:
        flat: dict[str, int] = {}
        for i in range(0, len(raw), 2):
            key = str(raw[i])
            value = int(raw[i + 1]) if i + 1 < len(raw) else 0
            flat[key] = value
        return flat
