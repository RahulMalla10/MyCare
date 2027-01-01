import re
from collections.abc import Sequence

from app.assistant.retrieval import Evidence


_LAB_QUESTION = re.compile(
    r"\b(?:lab(?:oratory)?|blood test|blood tests|test report|test results)\b",
    re.IGNORECASE,
)
_LAB_SUMMARY_REQUEST = re.compile(
    r"\b(?:suggest|mean|show|results?|summary|summarise|summarize|interpret|understand)\b",
    re.IGNORECASE,
)
_FLAGGED_RESULT = re.compile(
    r"^(?P<name>[A-Za-z][A-Za-z0-9 /_-]*?)\s+"
    r"(?:\d[\d,.]*(?:/\d[\d,.]*)?)\s+\((?P<flag>[HL])\)",
    re.IGNORECASE | re.MULTILINE,
)


def lab_report_answer(
    question: str,
    evidence: Sequence[Evidence],
) -> tuple[str, list[Evidence]] | None:
    if not _LAB_QUESTION.search(question) or not _LAB_SUMMARY_REQUEST.search(question):
        return None

    lab_sources = [
        item
        for item in evidence
        if item.source_type == "DOCUMENT_EXTRACTED"
        and (
            "laboratory" in item.label.casefold()
            or "lab report" in item.label.casefold()
            or "test result" in item.text.casefold()
            or "test result unit reference range" in item.text.casefold()
        )
    ]
    if not lab_sources:
        return None

    high: list[str] = []
    low: list[str] = []
    used_sources: dict[str, Evidence] = {}
    for item in lab_sources:
        matches = list(_FLAGGED_RESULT.finditer(item.text))
        if not matches:
            continue
        for match in matches:
            name = re.sub(r"\s+", " ", match.group("name")).strip()
            if re.search(r"\s\d[\d,.]*(?:/\d[\d,.]*)?$", name):
                continue
            if not name:
                continue
            if name not in high and name not in low:
                if match.group("flag").upper() == "H":
                    high.append(name)
                else:
                    low.append(name)
            used_sources[item.citation_id] = item

    if not used_sources:
        return (
            "The lab report has been uploaded, but the extracted text does not clearly "
            f"identify a clearly flagged current result [{lab_sources[0].citation_id}].",
            lab_sources,
        )

    sentences: list[str] = []
    source_ids = ", ".join(f"[{citation_id}]" for citation_id in used_sources)
    if high:
        sentences.append(
            f"lab report marks {', '.join(high)} as above the shown reference range"
        )
    if low:
        sentences.append(
            f"it marks {', '.join(low)} as below the shown reference range"
        )
    answer = "The " + "; and ".join(sentences) + f" {source_ids}."
    return answer, list(used_sources.values())
