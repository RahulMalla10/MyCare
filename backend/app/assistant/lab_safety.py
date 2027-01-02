import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.assistant.retrieval import Evidence


_LAB_QUESTION = re.compile(
    r"\b(?:lab(?:oratory)?|blood test|blood tests|blood work|test report|test results?|"
    r"report|results?)\b",
    re.IGNORECASE,
)
_LAB_SUMMARY_REQUEST = re.compile(
    r"\b(?:suggest|mean|show|results?|summary|summarise|summarize|interpret|understand|"
    r"range|normal|abnormal|high|low|flagged|within|outside|recommend\w*|advice|"
    r"next steps?|what should i do|what can i do|elevated|raised)\b",
    re.IGNORECASE,
)
_LAB_SOURCE = re.compile(
    r"\b(?:lab(?:oratory)?\s*(?:report|results?|tests?)|test\s+results?|"
    r"reference\s+range|normal\s+range|specimen|hba1c|a1c|glucose|blood sugar|"
    r"cholesterol|triglycerides?|creatinine|egfr|tsh|t3|t4|alt|ast|bilirubin|"
    r"haemoglobin|hemoglobin|white blood cells|wbc|rbc|platelets|sodium|potassium|"
    r"chloride|calcium|urea|ferritin|iron|crp|esr|uric acid|vitamin\s+[db12]|"
    r"blood pressure|pulse|temperature|oxygen saturation|bmi)\b",
    re.IGNORECASE,
)
_RESULT_VALUE = re.compile(
    r"(?<![\w.])(?P<value>[+-]?\d[\d,]*(?:\.\d+)?"
    r"(?:/\d[\d,]*(?:\.\d+)?)?)(?![\w.])"
)
_DATE_TOKEN = re.compile(
    r"\b\d{4}-\d{1,2}-\d{1,2}\b|\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b|"
    r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
    r"Dec(?:ember)?)\.?\s+\d{1,2},?\s+\d{4}\b",
    re.IGNORECASE,
)
_ANALYTE_NUMBER_SUFFIX = re.compile(r"\d{1,2}[- ](?:OH|hydroxy)\b", re.IGNORECASE)
_NUMBER_LITERAL = r"\d[\d,]*(?:\.\d+)?(?:/\d[\d,]*(?:\.\d+)?)?"
_REFERENCE_RANGE = re.compile(
    rf"(?P<low>{_NUMBER_LITERAL})\s*(?:-|–|—|\bto\b)\s*(?P<high>{_NUMBER_LITERAL})"
    rf"|(?P<operator><=|>=|≤|≥|<|>|less\s+than|greater\s+than|below|under|"
    rf"above|over|at\s+most|at\s+least|no\s+more\s+than|no\s+less\s+than)\s*"
    rf"(?P<threshold>{_NUMBER_LITERAL})",
    re.IGNORECASE,
)
_UNIT = re.compile(
    r"^\s*(?P<unit>%|mmol/L|mmol/mol|mg/dL|mg/L|g/dL|g/L|μmol/L|µmol/L|"
    r"mEq/L|mIU/L|μIU/mL|µIU/mL|IU/L|U/L|ng/mL|ng/dL|pg/mL|pg|fL|"
    r"10\^?\d+/L|x10\^?\d+/L|cells?/(?:μL|µL|uL)|mmHg|cm|kg|mL|min)"
    r"(?=$|\s|[),;])",
    re.IGNORECASE,
)
_FLAG = re.compile(r"\(\s*(?P<flag>H|L)\s*\)", re.IGNORECASE)
_INVALID_ROW_NAME = re.compile(
    r"^(?:date|time|age|page|sample|specimen|patient|reference|normal|result|"
    r"unit|range|comment|interpretation|recommendation|assessment)\b",
    re.IGNORECASE,
)
_RECOMMENDATION_HEADING = re.compile(
    r"^\s*(?:recommendations?|advice|plan|impression|follow[- ]?up)\s*:?\s*$",
    re.IGNORECASE,
)
_RECOMMENDATION_LINE = re.compile(
    r"\b(?:recommend(?:ation|ed)?|advised|advice|plan|impression|follow[- ]?up|"
    r"repeat|recheck|consult|refer(?:red|ral)?)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class _LabFinding:
    source: Evidence
    name: str
    value: str
    unit: str
    reference_range: str | None
    status: str | None


def _decimal(value: str) -> Decimal | None:
    try:
        return Decimal(value.replace(",", ""))
    except InvalidOperation:
        return None


def _components(value: str) -> tuple[Decimal, ...] | None:
    parts = value.split("/")
    parsed = tuple(_decimal(part) for part in parts)
    if any(part is None for part in parsed):
        return None
    return tuple(part for part in parsed if part is not None)


def _compare_to_range(value: str, match: re.Match[str]) -> str | None:
    actual = _components(value)
    if actual is None:
        return None

    if match.group("low") is not None and match.group("high") is not None:
        low = _components(match.group("low"))
        high = _components(match.group("high"))
        if low is None or high is None or len(actual) != len(low) or len(actual) != len(high):
            return None
        below = any(item < minimum for item, minimum in zip(actual, low))
        above = any(item > maximum for item, maximum in zip(actual, high))
        if below and above:
            return "outside"
        if below:
            return "below"
        if above:
            return "above"
        return "within"

    threshold = _components(match.group("threshold"))
    if threshold is None or len(actual) != len(threshold):
        return None
    operator = re.sub(r"\s+", " ", match.group("operator").casefold())
    boundary = threshold
    if operator in {"<", "less than", "below", "under"}:
        below = any(item < limit for item, limit in zip(actual, boundary))
        above = any(item >= limit for item, limit in zip(actual, boundary))
        if below and above:
            return "outside"
        return "within" if below else "above"
    if operator in {"<=", "≤", "at most", "no more than"}:
        below = any(item <= limit for item, limit in zip(actual, boundary))
        above = any(item > limit for item, limit in zip(actual, boundary))
        if below and above:
            return "outside"
        return "within" if below else "above"
    if operator in {">", "greater than", "above", "over"}:
        below = any(item <= limit for item, limit in zip(actual, boundary))
        above = any(item > limit for item, limit in zip(actual, boundary))
        if below and above:
            return "outside"
        return "within" if above else "below"
    below = any(item < limit for item, limit in zip(actual, boundary))
    above = any(item >= limit for item, limit in zip(actual, boundary))
    if below and above:
        return "outside"
    return "within" if above else "below"


def _finding_from_line(source: Evidence, raw_line: str) -> _LabFinding | None:
    line = raw_line.strip().lstrip("|•-* ").strip()
    date_spans = [match.span() for match in _DATE_TOKEN.finditer(line)]
    result_match = None
    name = ""
    for match in _RESULT_VALUE.finditer(line):
        if any(start <= match.start() and match.end() <= end for start, end in date_spans):
            continue
        if _ANALYTE_NUMBER_SUFFIX.match(line[match.start():]):
            continue
        candidate_name = _DATE_TOKEN.sub(" ", line[:match.start()])
        candidate_name = re.sub(r"\s+", " ", candidate_name.strip(" \t|:*-"))
        candidate_name = re.sub(
            r"^(?:test|analyte)\s+",
            "",
            candidate_name,
            flags=re.IGNORECASE,
        )
        if (
            not candidate_name
            or len(candidate_name) > 80
            or _INVALID_ROW_NAME.search(candidate_name)
            or not re.search(r"[A-Za-z]", candidate_name)
        ):
            continue
        result_match = match
        name = candidate_name
        break
    if result_match is None:
        return None

    tail = line[result_match.end():]
    stripped_tail = tail.lstrip()
    flag_match = _FLAG.match(stripped_tail)
    flag = flag_match.group("flag").upper() if flag_match else None
    unit_search_start = flag_match.end() if flag_match else 0
    unit_match = _UNIT.match(stripped_tail[unit_search_start:])
    if flag_match is None and unit_match is not None:
        flag_match = _FLAG.match(stripped_tail[unit_match.end():].lstrip())
        flag = flag_match.group("flag").upper() if flag_match else None
    unit = unit_match.group("unit") if unit_match else ""
    range_match = _REFERENCE_RANGE.search(_DATE_TOKEN.sub(" ", tail))
    range_text = range_match.group().strip() if range_match else None
    range_status = (
        _compare_to_range(result_match.group("value"), range_match)
        if range_match
        else None
    )
    flag_status = {"H": "above", "L": "below"}.get(flag or "")
    status = (
        "conflict"
        if flag_status and range_status and flag_status != range_status
        else flag_status or range_status
    )
    display_value = result_match.group("value")
    if unit:
        display_value = f"{display_value}{unit}" if unit == "%" else f"{display_value} {unit}"
    return _LabFinding(
        source=source,
        name=name,
        value=display_value,
        unit=unit,
        reference_range=range_text,
        status=status,
    )


def _report_recommendations(source: Evidence) -> list[str]:
    lines = [re.sub(r"\s+", " ", line).strip() for line in source.text.splitlines()]
    recommendations: list[str] = []
    for index, line in enumerate(lines):
        if not line:
            continue
        if _RECOMMENDATION_HEADING.fullmatch(line):
            following = next((candidate for candidate in lines[index + 1:] if candidate), "")
            if following and not _RECOMMENDATION_HEADING.fullmatch(following):
                recommendations.append(following)
        elif _RECOMMENDATION_LINE.search(line):
            recommendations.append(line)
    return list(dict.fromkeys(item[:400] for item in recommendations))[:3]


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
            or _LAB_SOURCE.search(item.label)
            or _LAB_SOURCE.search(item.text)
        )
    ]
    if not lab_sources:
        return None

    findings: list[_LabFinding] = []
    seen: set[tuple[str, str, str | None, object]] = set()
    for source in lab_sources:
        for raw_line in source.text.splitlines():
            finding = _finding_from_line(source, raw_line)
            if finding is None:
                continue
            identity = (
                finding.name.casefold(),
                finding.value.casefold(),
                finding.reference_range,
                source.source_date,
            )
            if identity not in seen:
                seen.add(identity)
                findings.append(finding)

    used_sources: dict[str, Evidence] = {}
    lines = ["Compared with reference ranges or flags printed in the report (not a diagnosis):"]
    for status, heading in (
        ("above", "Above range or flagged high"),
        ("below", "Below range or flagged low"),
        ("within", "Within the stated range"),
        ("outside", "Outside the stated range"),
        ("conflict", "Needs review because the report indicators conflict"),
        (None, "Not classified from the report"),
    ):
        group = [finding for finding in findings if finding.status == status]
        if not group:
            continue
        lines.append(f"{heading}:")
        for finding in group:
            range_text = (
                f"; printed range {finding.reference_range}"
                if finding.reference_range
                else ""
            )
            lines.append(
                f"- {finding.name}: {finding.value}{range_text} "
                f"[{finding.source.citation_id}]"
            )
            used_sources[finding.source.citation_id] = finding.source

    recommendations: list[tuple[Evidence, str]] = []
    for source in lab_sources:
        recommendations.extend(
            (source, recommendation)
            for recommendation in _report_recommendations(source)
        )
    if recommendations:
        lines.append(
            "The report documents these recommendations or follow-ups as historical text, "
            "not new instructions; confirm they still apply:"
        )
        for source, recommendation in recommendations[:4]:
            lines.append(f'- "{recommendation}" [{source.citation_id}]')
            used_sources[source.citation_id] = source
    else:
        lines.append(
            "I did not find an explicit recommendation in the extracted report text. "
            "Out-of-range results can have different causes and are not a diagnosis; "
            "review them with your clinician. Do not change medicines based on this summary."
        )
        if not used_sources:
            used_sources[lab_sources[0].citation_id] = lab_sources[0]

    return "\n".join(lines), list(used_sources.values())
