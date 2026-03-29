import re
from collections import defaultdict
from typing import Any


class SimilarityService:
    @staticmethod
    def _clean_snippet(text: str, max_len: int = 280) -> str:
        compact = re.sub(r"\s+", " ", text or "").strip()
        if not compact:
            return ""
        return compact[:max_len] + "..." if len(compact) > max_len else compact

    @staticmethod
    def _normalize_scalar(value: Any, default: str) -> str:
        if isinstance(value, list):
            return str(value[0]) if value else default
        if value is None or value == "":
            return default
        return str(value)

    @staticmethod
    def split_into_sentences(text: str) -> list[str]:
        normalized = re.sub(r"\s+", " ", text).strip()
        if not normalized:
            return []
        return [s.strip() for s in re.split(r"(?<=[.!?])\s+", normalized) if s.strip()]

    @staticmethod
    def aggregate_similarity(sentence_results: list[list[dict[str, Any]]]) -> tuple[float, list[dict[str, Any]]]:
        if not sentence_results:
            return 0.0, []

        matched_sentence_count = sum(1 for hits in sentence_results if hits)
        similarity_percentage = (matched_sentence_count / len(sentence_results)) * 100

        by_document: dict[str, dict[str, Any]] = defaultdict(
            lambda: {
                "id": "inconnu",
                "title": "Sans titre",
                "author": "inconnu",
                "score": 0.0,
                "matches": 0,
                "snippets": [],
            }
        )

        for hits in sentence_results:
            for hit in hits:
                doc_id = str(hit.get("id", "inconnu"))
                title = SimilarityService._normalize_scalar(hit.get("title"), "Sans titre")
                author = SimilarityService._normalize_scalar(hit.get("author"), "inconnu")
                dedupe_key = f"{title.lower()}::{author.lower()}"
                snippet = SimilarityService._clean_snippet(
                    SimilarityService._normalize_scalar(hit.get("snippet"), "")
                )
                matched_sentence = SimilarityService._clean_snippet(
                    SimilarityService._normalize_scalar(hit.get("matched_sentence"), "")
                )

                by_document[dedupe_key]["id"] = doc_id
                by_document[dedupe_key]["title"] = title
                by_document[dedupe_key]["author"] = author
                by_document[dedupe_key]["matches"] += 1

                raw_score = hit.get("score")
                score_value = float(raw_score) if raw_score not in (None, "") else 1.0
                by_document[dedupe_key]["score"] += score_value

                snippet_bucket = by_document[dedupe_key]["snippets"]
                if snippet and snippet not in snippet_bucket and len(snippet_bucket) < 3:
                    snippet_bucket.append(snippet)
                elif matched_sentence and matched_sentence not in snippet_bucket and len(snippet_bucket) < 3:
                    snippet_bucket.append(matched_sentence)

        for entry in by_document.values():
            snippets = entry.get("snippets", [])
            entry["primary_snippet"] = SimilarityService._clean_snippet(snippets[0]) if snippets else ""

        ranked = sorted(
            by_document.values(),
            key=lambda item: (item["matches"], item["score"]),
            reverse=True,
        )

        return round(similarity_percentage, 2), ranked
