import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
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
_RANGE_OPERATOR_BEFORE_VALUE = re.compile(
    r"\(?\s*(?:<=|>=|<|>|≤|≥|below|above|under|over)\s*:?\s*$",
    re.IGNORECASE,
)
_QUALITATIVE_RESULT_LABEL = re.compile(
    r"(?:=|:)\s*(?:normal|nil|negative|positive|trace|absent|present|"
    r"not detected|detected)\b",
    re.IGNORECASE,
)
_MEASUREMENT_LOOKUP = re.compile(
    r"\b(?:level|levels|result|results|value|values|reading|readings|measurement|"
    r"measurements|concentration|measured|range|normal|abnormal|high|low|flagged|"
    r"elevated)\b",
    re.IGNORECASE,
)
_RANGE_CHECK_QUESTION = re.compile(
    r"\b(?:is|are|was|were|does|do)\b.{0,80}\b(?:safe|normal|abnormal|high|low)\b|"
    r"\b(?:in|inside|within|out\s+of|outside)\s+(?:the\s+)?"
    r"(?:printed\s+|normal\s+|safe\s+)?range\b|"
    r"\b(?:safe|normal|abnormal)\s+range\b",
    re.IGNORECASE,
)
_PERSONAL_RESULT_REFERENCE = re.compile(r"\b(?:my|our|personal|recorded)\b", re.IGNORECASE)
_CONTEXT_REFERENCE = re.compile(r"\b(?:it|that|this|those|these|same|one)\b", re.IGNORECASE)
_MEDICINE_LOOKUP = re.compile(
    r"\b(?:medicine|medication|drug|dose|dosage|strength|prescription|tablet|capsule|"
    r"take|taking|stopped|start|stop|restart|change|increase|decrease)\b",
    re.IGNORECASE,
)
_INTERPRETATION_REQUEST = re.compile(
    r"\b(?:why|cause|causes|explain|explanation|mean|means|suggest|interpret|"
    r"advice|recommend|recommendation)\b|"
    r"\bwhat\s+(?:can|should)\s+i\s+do\b",
    re.IGNORECASE,
)
_QUERY_STOP_WORDS = {
    "a",
    "about",
    "an",
    "and",
    "are",
    "be",
    "below",
    "can",
    "current",
    "did",
    "do",
    "does",
    "elevated",
    "find",
    "for",
    "from",
    "give",
    "high",
    "in",
    "is",
    "latest",
    "level",
    "levels",
    "low",
    "me",
    "measurement",
    "measurements",
    "my",
    "normal",
    "of",
    "on",
    "or",
    "our",
    "please",
    "range",
    "ranges",
    "reading",
    "readings",
    "recorded",
    "report",
    "reports",
    "result",
    "results",
    "show",
    "s",
    "safe",
    "the",
    "their",
    "them",
    "these",
    "this",
    "those",
    "to",
    "value",
    "values",
    "was",
    "were",
    "what",
    "when",
    "where",
    "which",
    "with",
    "you",
    "your",
}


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
        prefix = line[:match.start()]
        if _REFERENCE_RANGE.search(prefix) and _QUALITATIVE_RESULT_LABEL.search(prefix):
            continue
        operator_match = _RANGE_OPERATOR_BEFORE_VALUE.search(prefix)
        if operator_match:
            previous_token = prefix[:operator_match.start()].strip().rsplit(None, maxsplit=1)
            if previous_token and _UNIT.match(previous_token[-1]):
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


def _query_analyte_terms(question: str) -> set[str]:
    return {
        token
        for token in re.findall(r"\b[a-z0-9]+\b", question.casefold())
        if not token.isdigit() and token not in _QUERY_STOP_WORDS
    }


def lab_measurement_answer(
    question: str,
    evidence: Sequence[Evidence],
    *,
    context_question: str | None = None,
) -> tuple[str, list[Evidence]] | None:
    if _MEDICINE_LOOKUP.search(question) or _INTERPRETATION_REQUEST.search(question):
        return None
    if not (
        _MEASUREMENT_LOOKUP.search(question)
        or _PERSONAL_RESULT_REFERENCE.search(question)
    ):
        return None

    query_terms = _query_analyte_terms(question)
    if context_question and _CONTEXT_REFERENCE.search(question):
        query_terms = _query_analyte_terms(context_question) or query_terms
    if not query_terms:
        return None
    specific_terms = {
        term for term in query_terms if not re.fullmatch(r"[a-z]\d+", term)
    } or query_terms

    groups: dict[
        tuple[str, str, str | None, str | None, date | None],
        tuple[_LabFinding, list[Evidence]],
    ] = {}
    for source in evidence:
        if source.source_type != "DOCUMENT_EXTRACTED":
            continue
        for raw_line in source.text.splitlines():
            finding = _finding_from_line(source, raw_line)
            if finding is None:
                continue
            finding_terms = _query_analyte_terms(finding.name)
            if not specific_terms.intersection(finding_terms):
                continue

            identity = (
                re.sub(r"\s+", " ", finding.name.casefold()),
                finding.value.casefold(),
                finding.reference_range,
                finding.status,
                source.source_date,
            )
            if identity not in groups:
                groups[identity] = (finding, [])
            matched_sources = groups[identity][1]
            if all(item.citation_id != source.citation_id for item in matched_sources):
                matched_sources.append(source)

    if not groups:
        return None

    status_labels = {
        "above": "above the printed range or flagged high",
        "below": "below the printed range or flagged low",
        "within": "within the printed range",
        "outside": "outside the printed range",
        "conflict": "the report's flag conflicts with its printed range",
    }
    findings = sorted(
        groups.values(),
        key=lambda group: (
            group[0].source.source_date is not None,
            group[0].source.source_date or date.min,
        ),
        reverse=True,
    )
    if _RANGE_CHECK_QUESTION.search(question):
        if len(findings) == 1:
            finding, sources = findings[0]
            citations = " ".join(f"[{item.citation_id}]" for item in sources)
            if finding.status == "within" and finding.reference_range:
                answer = (
                    f"By the range printed in your report, yes: {finding.name} at "
                    f"{finding.value} is within {finding.reference_range} {citations}.\n"
                    "That means the recorded value falls inside the lab's stated "
                    f"reference limits {citations}. "
                    "A reference range is a comparison guide, not a "
                    f"personalized guarantee of safety {citations}."
                )
            elif finding.status in {"above", "below", "outside"}:
                status_label = {
                    "above": "above",
                    "below": "below",
                    "outside": "outside",
                }[finding.status]
                range_details = (
                    f" ({finding.reference_range})" if finding.reference_range else ""
                )
                answer = (
                    f"No: {finding.name} at {finding.value} is {status_label} the "
                    f"report's printed range{range_details} {citations}.\n"
                    "This describes the comparison with the lab's range; it does not "
                    f"by itself determine personal safety {citations}."
                )
            elif finding.status == "conflict":
                answer = (
                    f"I can't reliably say whether {finding.name} is in range because "
                    f"the report's flag conflicts with its printed range {citations}."
                )
            else:
                answer = (
                    f"I can't tell whether {finding.name} is in range because this "
                    f"record does not provide a usable printed range {citations}."
                )
            return answer, sources

        lines = ["Here is how each matching result compares with its report:"]
        used_sources: dict[str, Evidence] = {}
        for finding, sources in findings:
            citations = " ".join(f"[{item.citation_id}]" for item in sources)
            if finding.status == "within":
                comparison = f"within the printed range ({finding.reference_range})"
            elif finding.status in {"above", "below", "outside"}:
                comparison = f"{finding.status} the printed range ({finding.reference_range})"
            elif finding.status == "conflict":
                comparison = "unclear because the report's flag conflicts with its range"
            else:
                comparison = "not classifiable because no usable printed range is shown"
            lines.append(
                f"- {finding.name}: {finding.value}, {comparison} {citations}"
            )
            used_sources.update((item.citation_id, item) for item in sources)
        return "\n".join(lines), list(used_sources.values())

    lines = ["Recorded result(s):"]
    used_sources: dict[str, Evidence] = {}
    for finding, sources in findings:
        details = [f"{finding.name}: {finding.value}"]
        if finding.reference_range:
            details.append(f"printed range {finding.reference_range}")
        if finding.status:
            details.append(status_labels[finding.status])
        if finding.source.source_date:
            details.append(
                f"document date {finding.source.source_date.isoformat()}"
            )
        citations = " ".join(f"[{item.citation_id}]" for item in sources)
        lines.append(f"- {'; '.join(details)} {citations}")
        used_sources.update((item.citation_id, item) for item in sources)

    return "\n".join(lines), list(used_sources.values())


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
