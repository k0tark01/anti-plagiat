from pathlib import Path
from typing import Any
import importlib
import re


class ReportService:
    @staticmethod
    def _safe_snippet_for_pdf(text: str, max_len: int = 320) -> str:
        compact = re.sub(r"\s+", " ", (text or "")).strip()
        if not compact:
            return "Aucun extrait disponible"

        if len(compact) > max_len:
            compact = compact[:max_len] + "..."

        # Insert soft break opportunities for very long tokens.
        compact = re.sub(r"(\S{45})(?=\S)", r"\1 ", compact)
        return compact

    @staticmethod
    def _risk_level(similarity: float) -> str:
        if similarity <= 15:
            return "Faible"
        if similarity <= 40:
            return "Moyen"
        return "Eleve"

    @staticmethod
    def generate_pdf_report(output_path: Path, payload: dict[str, Any]) -> Path:
        colors = importlib.import_module("reportlab.lib.colors")
        pagesizes = importlib.import_module("reportlab.lib.pagesizes")
        styles_module = importlib.import_module("reportlab.lib.styles")
        units = importlib.import_module("reportlab.lib.units")
        platypus = importlib.import_module("reportlab.platypus")

        doc = platypus.SimpleDocTemplate(
            str(output_path),
            pagesize=pagesizes.A4,
            leftMargin=22 * units.mm,
            rightMargin=22 * units.mm,
            topMargin=18 * units.mm,
            bottomMargin=18 * units.mm,
        )

        sample_styles = styles_module.getSampleStyleSheet()
        title_style = styles_module.ParagraphStyle(
            "ReportTitle",
            parent=sample_styles["Heading1"],
            textColor=colors.white,
            alignment=1,
            fontSize=16,
            leading=20,
            spaceAfter=0,
        )
        subtitle_style = styles_module.ParagraphStyle(
            "Subtitle",
            parent=sample_styles["Normal"],
            textColor=colors.HexColor("#34495E"),
            fontSize=10,
            leading=13,
        )
        normal_style = sample_styles["BodyText"]

        story = []

        header_table = platypus.Table(
            [[platypus.Paragraph("Rapport d'analyse de plagiat", title_style)]],
            colWidths=[doc.width],
        )
        header_table.setStyle(
            platypus.TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#1F3A5F")),
                    ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#16324F")),
                    ("TOPPADDING", (0, 0), (-1, -1), 10),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                ]
            )
        )
        story.append(header_table)
        story.append(platypus.Spacer(1, 10))

        similarity = float(payload.get("similarity", 0))
        risk_level = ReportService._risk_level(similarity)
        risk_color = {
            "Faible": colors.HexColor("#1E8449"),
            "Moyen": colors.HexColor("#B9770E"),
            "Eleve": colors.HexColor("#C0392B"),
        }.get(risk_level, colors.black)

        summary_data = [
            ["Fichier", str(payload.get("filename", "inconnu"))],
            ["Auteur", str(payload.get("author", "inconnu"))],
            ["Nombre de mots", str(payload.get("word_count", 0))],
            ["Similarite", f"{similarity}%"],
            ["Niveau de risque", risk_level],
        ]
        summary_table = platypus.Table(summary_data, colWidths=[doc.width * 0.28, doc.width * 0.72])
        summary_table.setStyle(
            platypus.TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#D5D8DC")),
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EBF2F7")),
                    ("TEXTCOLOR", (0, 4), (1, 4), risk_color),
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(summary_table)
        story.append(platypus.Spacer(1, 12))

        story.append(platypus.Paragraph("Documents les plus correspondants", sample_styles["Heading3"]))
        story.append(platypus.Spacer(1, 4))

        matches = payload.get("matches", [])[:25]
        if matches:
            table_rows = [["Document", "Hits", "Score", "Matched Snippet"]]
            for match in matches:
                snippet = str(match.get("primary_snippet") or "").strip()
                if not snippet:
                    snippets = match.get("snippets", [])
                    if isinstance(snippets, list) and snippets:
                        snippet = str(snippets[0])
                snippet = ReportService._safe_snippet_for_pdf(snippet)

                score_value = float(match.get("score", 0.0)) if match.get("score") not in (None, "") else 0.0
                doc_cell = f"{match.get('title', 'Untitled')}\nID: {match.get('id', 'n/a')}"
                table_rows.append(
                    [
                        platypus.Paragraph(doc_cell, normal_style),
                        str(match.get("matches", 0)),
                        f"{round(score_value, 3)}",
                        platypus.Paragraph(snippet, subtitle_style),
                    ]
                )

            match_table = platypus.Table(
                table_rows,
                colWidths=[doc.width * 0.30, doc.width * 0.08, doc.width * 0.10, doc.width * 0.52],
                repeatRows=1,
            )
            match_table.setStyle(
                platypus.TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D0D3D4")),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3A5F")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8F9F9")]),
                        ("TOPPADDING", (0, 0), (-1, -1), 5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.append(match_table)
        else:
            story.append(platypus.Paragraph("Aucun document correspondant dans le corpus de reference.", normal_style))

        doc.build(story)
        return output_path
