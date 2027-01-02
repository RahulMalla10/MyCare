import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.assistant.retrieval import Evidence


_CITATION = re.compile(r"\[(E\d{3,})\]")
_DATE_ISO = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
_DATE_TEXT = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December|"
    r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\s+"
    r"(\d{1,2})(?:st|nd|rd|th)?[,]?\s+(20\d{2})\b",
    re.IGNORECASE,
)
_DATE_TEXT_REVERSED = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+"
    r"(January|February|March|April|May|June|July|August|September|October|November|December|"
    r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[,]?\s+(20\d{2})\b",
    re.IGNORECASE,
)
_NUMBER = re.compile(
    r"(?<![\w.])(\d[\d,]*(?:\.\d+)?(?:/\d+(?:\.\d+)?)?)\s*(?:\([HL]\)\s*)?"
    r"(mmol/mol|mmol/L|mmHg|mg/dL|mg/L|g/dL|g/L|μmol/L|µmol/L|mEq/L|mIU/L|"
    r"μIU/mL|µIU/mL|IU/L|U/L|ng/mL|ng/dL|pg/mL|pg|fL|10\^?\d+/L|x10\^?\d+/L|"
    r"cells?/(?:μL|µL|uL)|micrograms?|mcg|μg|µg|milligrams?|mg|kilograms?|kg|"
    r"grams?|g|milliliters?|millilitres?|mL|ml|liters?|litres?|L|cm|mm|%|"
    r"days?|weeks?|months?|years?)?"
    r"(?=\s|[.,;!?)]|$)",
    re.IGNORECASE,
)
_UNSAFE_MEDICINE_ADVICE = re.compile(
    r"\b(?:you\s+(?:should|must|need to|have to|can|may|might want to|may want to)|please|"
    r"go ahead and|it is (?:safe|okay|fine|better|best|safer) to|"
    r"i (?:recommend|suggest|advise)(?: that you)?|consider)\s+(?:not\s+)?"
    r"(?:take|start|stop|change|increase|decrease|restart|resume|skip|double|halve)\b"
    r"|\b(?:take|start|stop|change|increase|decrease|restart|resume|skip|double|halve)"
    r"\s+(?:two|three|one|an extra|\d+)\s+(?:\d+\s*mg\s+)?(?:tablet|tablets|pill|pills)\b"
    r"|\b(?:do not|don't|avoid)\s+(?:take|start|stop|change|increase|decrease|"
    r"restart|resume|skip|double|halve)\b|"
    r"^\s*(?:[-*]\s*)?(?:take|start|stop|change|increase|decrease|restart|resume|"
    r"skip|double|halve)\b",
    re.IGNORECASE | re.MULTILINE,
)
_SAFE_UNCITED = re.compile(
    r"^(?:please ask|ask|contact|check with|speak with|talk to)\s+"
    r"(?:your\s+)?(?:doctor|pharmacist|healthcare professional)\b",
    re.IGNORECASE,
)
_HEADING = re.compile(r"^\*{0,2}[^:\n]{1,80}:\*{0,2}$")


@dataclass(frozen=True)
class GuardResult:
    verified: bool
    citation_ids: tuple[str, ...]
    reason: str | None = None


def verify_answer(answer: str, evidence: list[Evidence]) -> GuardResult:
    evidence_by_id = {item.citation_id: item for item in evidence}
    citation_ids = tuple(dict.fromkeys(_CITATION.findall(answer)))
    if not citation_ids:
        return GuardResult(False, (), "The draft did not cite any evidence.")
    unknown = set(citation_ids) - evidence_by_id.keys()
    if unknown:
        return GuardResult(False, (), "The draft cited an unknown source.")
    if _UNSAFE_MEDICINE_ADVICE.search(answer):
        return GuardResult(False, citation_ids, "The draft may instruct a medicine change.")

    for line in answer.splitlines():
        text = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip()
        if not text or _HEADING.fullmatch(text):
            continue
        segments = re.split(r"(?<=[.!?])\s+(?!\[E\d+\])", text)
        for segment in segments:
            claim = segment.strip()
            if not claim:
                continue
            cited = tuple(dict.fromkeys(_CITATION.findall(claim)))
            if not cited:
                if _SAFE_UNCITED.match(claim):
                    continue
                return GuardResult(False, citation_ids, "A claim did not include a source citation.")
            cited_text = "\n".join(
                "\n".join(
                    filter(
                        None,
                        (
                            evidence_by_id[item].text,
                            evidence_by_id[item].source_date.isoformat()
                            if evidence_by_id[item].source_date
                            else None,
                        ),
                    )
                )
                for item in cited
            )
            clean_claim = _CITATION.sub("", claim)
            if not _dates_supported(clean_claim, cited_text):
                return GuardResult(False, citation_ids, "A date was not supported by its cited source.")
            if not _numbers_supported(clean_claim, cited_text):
                return GuardResult(False, citation_ids, "A number or unit was not supported by its cited source.")

    return GuardResult(True, citation_ids)


def _dates(text: str) -> set[str]:
    found: set[str] = set()
    for match in _DATE_ISO.finditer(text):
        try:
            found.add(date.fromisoformat(match.group(1)).isoformat())
        except ValueError:
            found.add(match.group(1))
    for match in _DATE_TEXT.finditer(text):
        raw = f"{match.group(1)} {match.group(2)} {match.group(3)}"
        for pattern in ("%B %d %Y", "%b %d %Y"):
            try:
                found.add(datetime.strptime(raw, pattern).date().isoformat())
                break
            except ValueError:
                continue
    for match in _DATE_TEXT_REVERSED.finditer(text):
        raw = f"{match.group(2)} {match.group(1)} {match.group(3)}"
        for pattern in ("%B %d %Y", "%b %d %Y"):
            try:
                found.add(datetime.strptime(raw, pattern).date().isoformat())
                break
            except ValueError:
                continue
    return found


def _without_dates(text: str) -> str:
    text = _DATE_ISO.sub(" ", text)
    text = _DATE_TEXT.sub(" ", text)
    return _DATE_TEXT_REVERSED.sub(" ", text)


def _measurement(value: str, unit: str | None) -> tuple[str, str]:
    try:
        cleaned = value.replace(",", "")
        if "/" in cleaned:
            numerator, denominator = cleaned.split("/", maxsplit=1)
            number = Decimal(numerator) / Decimal(denominator)
        else:
            number = Decimal(cleaned)
    except InvalidOperation:
        number = Decimal(0)
    canonical_unit = (unit or "").casefold().replace("µ", "μ")
    if canonical_unit in {"milligram", "milligrams"}:
        canonical_unit = "mg"
    if canonical_unit in {"gram", "grams", "g"}:
        number *= 1000
        canonical_unit = "mg"
    elif canonical_unit in {"microgram", "micrograms", "mcg", "μg"}:
        number /= 1000
        canonical_unit = "mg"
    elif canonical_unit in {"liter", "liters", "litre", "litres", "l"}:
        number *= 1000
        canonical_unit = "ml"
    elif canonical_unit in {"kilogram", "kilograms", "kg"}:
        number *= 1000
        canonical_unit = "g"
    elif canonical_unit in {"milliliter", "milliliters", "millilitre", "millilitres"}:
        canonical_unit = "ml"
    elif canonical_unit == "week":
        number *= 7
        canonical_unit = "days"
    elif canonical_unit in {"day", "week", "month", "year"}:
        canonical_unit += "s"
    normalized_number = format(number.normalize(), "f")
    return normalized_number, canonical_unit


def _numbers(text: str) -> set[tuple[str, str]]:
    without_dates = _without_dates(text)
    return {
        _measurement(match.group(1), match.group(2))
        for match in _NUMBER.finditer(without_dates)
    }


def _dates_supported(claim: str, evidence: str) -> bool:
    return _dates(claim) <= _dates(evidence)


def _numbers_supported(claim: str, evidence: str) -> bool:
    return _numbers(claim) <= _numbers(evidence)
