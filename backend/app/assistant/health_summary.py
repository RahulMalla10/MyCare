import re
from collections.abc import Sequence

from app.assistant.medicine_safety import raw_medicine_records
from app.assistant.retrieval import Evidence


_HEALTH_LINE = re.compile(
    r"\b(?:diagnos\w*|type\s+[12]\s+diabetes|high blood pressure|hypertension|"
    r"blood pressure|hba1c|glucose|cholesterol|ldl|hdl|triglycerides?|"
    r"creatinine|egfr|kidney function|admitted|hospitalized|hospital admission|"
    r"chest infection|ankle swelling|diabetic eye disease|return in|follow.?up date)\b|"
    r"\([HL]\)",
    re.IGNORECASE,
)
_HEALTH_LINE_NOISE = re.compile(
    r"^(?:assessment|diagnosis|symptoms?|hospital stay|screening result|"
    r"diabetes test|kidney function|cholesterol and fats|other tests|liver test|"
    r"for the next visit|for the next appointment|next visit|"
    r"discharged by\b|follow.?up\b)\s*:?\s*$",
    re.IGNORECASE,
)
_HEALTH_CONDITION = re.compile(
    r"\b(?:type\s+[12]\s+diabetes|high blood pressure|hypertension|"
    r"chest infection|ankle swelling|diabetic eye disease|diagnos\w*)\b",
    re.IGNORECASE,
)
_HEALTH_CONDITION_GROUPS = (
    re.compile(r"\btype\s+[12]\s+diabetes\b", re.IGNORECASE),
    re.compile(r"\b(?:high blood pressure|hypertension)\b", re.IGNORECASE),
    re.compile(r"\b(?:chest infection|pneumonia)\b", re.IGNORECASE),
    re.compile(r"\bankle swelling\b", re.IGNORECASE),
    re.compile(r"\bdiabetic eye disease\b", re.IGNORECASE),
)
_NON_PATIENT_SPECIFIC = re.compile(
    r"\b(?:mother|father|family history)\b|^\s*what is\b",
    re.IGNORECASE,
)
_MEDICINE_HISTORY_REQUEST = re.compile(
    r"\b(?:medicine|medication|drug|prescription|what to take|what should i take)\b",
    re.IGNORECASE,
)
_TREATMENT_REQUEST = re.compile(
    r"\b(?:what medicine|what medication|what treatment|what should i do|what to do|"
    r"what can i do|recommend(?:ation)?|treatment plan|care plan)\b",
    re.IGNORECASE,
)
_HEALTH_INTERPRETATION = re.compile(
    r"\b(?:well controlled|above target|below target|improved|still above)\b",
    re.IGNORECASE,
)
_MEASUREMENT = re.compile(
    r"(?P<value>\d[\d,]*(?:\.\d+)?(?:/\d[\d,]*(?:\.\d+)?)?)\s*"
    r"(?P<flag>\([HL]\))?\s*(?P<unit>mg/dL|mmHg|%)?",
    re.IGNORECASE,
)
_METRICS = (
    ("HbA1c", re.compile(r"\bhba1c\b", re.IGNORECASE), "%"),
    ("Fasting glucose", re.compile(r"\b(?:fasting glucose|glucose)\b", re.IGNORECASE), "mg/dL"),
    ("LDL cholesterol", re.compile(r"\bldl(?: cholesterol)?\b", re.IGNORECASE), "mg/dL"),
    ("HDL cholesterol", re.compile(r"\bhdl(?: cholesterol)?\b", re.IGNORECASE), "mg/dL"),
    ("Triglycerides", re.compile(r"\btriglycerides?\b", re.IGNORECASE), "mg/dL"),
    ("Blood pressure", re.compile(r"\bblood pressure\b", re.IGNORECASE), "mmHg"),
    ("White blood cells", re.compile(r"\bwhite blood cells\b", re.IGNORECASE), ""),
    ("Creatinine", re.compile(r"\bcreatinine\b", re.IGNORECASE), "mg/dL"),
    ("eGFR", re.compile(r"\begfr\b", re.IGNORECASE), "mL/min/1.73 m2"),
)


def _metric_results(
    evidence: Sequence[Evidence],
    marker: re.Pattern[str],
    default_unit: str,
    exclude_discharge: bool = False,
) -> list[tuple[Evidence, str, str | None]]:
    results: list[tuple[Evidence, str, str | None]] = []
    seen: set[tuple[object, str]] = set()
    for item in evidence:
        if item.source_type != "DOCUMENT_EXTRACTED":
            continue
        if exclude_discharge and "discharge" in item.label.casefold():
            continue
        for raw_line in item.text.splitlines():
            match = marker.search(raw_line)
            if not match:
                continue
            measurement = _MEASUREMENT.search(raw_line, match.end())
            if not measurement:
                continue
            value = measurement.group("value").replace(",", "")
            key = (item.source_date, value)
            if key in seen:
                continue
            seen.add(key)
            unit = measurement.group("unit") or default_unit
            formatted_value = f"{value}{unit}" if unit == "%" else " ".join(filter(None, (value, unit)))
            results.append((item, formatted_value, measurement.group("flag")))
    if len(results) > 3:
        results = [results[0], *results[-2:]]
    return results


def comprehensive_health_answer(
    evidence: Sequence[Evidence],
    question: str,
) -> tuple[str, list[Evidence]]:
    findings: list[tuple[Evidence, str]] = []
    for item in evidence:
        if (
            item.source_type != "DOCUMENT_EXTRACTED"
            or "leaflet" in item.label.casefold()
        ):
            continue
        for raw_line in item.text.splitlines():
            passage = re.sub(r"\s+", " ", raw_line).strip()
            if (
                passage
                and not _HEALTH_LINE_NOISE.search(passage)
                and not _NON_PATIENT_SPECIFIC.search(passage)
                and (_HEALTH_LINE.search(passage) or _HEALTH_INTERPRETATION.search(passage))
            ):
                findings.append((item, passage))

    include_medicines = bool(_MEDICINE_HISTORY_REQUEST.search(question))
    medicines = raw_medicine_records(evidence, question) if include_medicines else []
    metrics = [
        (
            label,
            _metric_results(
                evidence,
                marker,
                unit,
                exclude_discharge=label == "Blood pressure",
            ),
        )
        for label, marker, unit in _METRICS
    ]
    metrics = [(label, results) for label, results in metrics if results]
    if not findings and not medicines and not metrics:
        return (
            "I couldn't find health findings or medicine details in the available records. "
            "I can't recommend a medicine or personal care plan; please discuss that with "
            "your clinician or pharmacist.",
            [],
        )

    if _TREATMENT_REQUEST.search(question):
        lines = [
            "I can summarize what your records say, but I can't choose a medicine or tell you "
            "what treatment to follow. Ask your clinician or pharmacist to confirm your current plan.",
        ]
    else:
        lines = ["This summarizes what your records document; it is not a new diagnosis."]

    used_sources: dict[str, Evidence] = {}
    condition_findings: list[tuple[Evidence, str]] = []
    for condition in _HEALTH_CONDITION_GROUPS:
        matching = [
            finding
            for finding in findings
            if condition.search(finding[1]) and _HEALTH_CONDITION.search(finding[1])
        ]
        if matching:
            condition_findings.append(matching[0])
            if matching[-1] != matching[0]:
                condition_findings.append(matching[-1])

    if condition_findings:
        lines.append("Conditions and events documented:")
        for item, passage in condition_findings:
            lines.append(f'- {item.source_date or "Date not recorded"}: "{passage}" [{item.citation_id}]')
            used_sources[item.citation_id] = item

    if metrics:
        lines.append("Selected measurement trends:")
        for label, results in metrics:
            values = []
            for item, value, flag in results:
                flag_text = " (flagged high)" if flag and flag.upper() == "(H)" else ""
                if flag and flag.upper() == "(L)":
                    flag_text = " (flagged low)"
                event_date = item.source_date.isoformat() if item.source_date else "date not recorded"
                values.append(f"{value} on {event_date}{flag_text}")
                used_sources[item.citation_id] = item
            citations = ", ".join(f"[{item.citation_id}]" for item, _, _ in results)
            lines.append(f"- {label}: {'; '.join(values)} {citations}.")

    interpretations = [
        finding for finding in findings if _HEALTH_INTERPRETATION.search(finding[1])
    ]
    if interpretations:
        lines.append("Recorded clinical assessments:")
        for item, passage in interpretations[-3:]:
            lines.append(f'- "{passage}" [{item.citation_id}]')
            used_sources[item.citation_id] = item

    if medicines:
        lines.append(
            "Medicine-related passages are historical document text, not instructions "
            "for what to take now; reports may conflict or be out of date:"
        )
        for item, passage in medicines:
            event_date = item.source_date.isoformat() if item.source_date else "date not recorded"
            lines.append(f'- {event_date}, {item.label}: "{passage}" [{item.citation_id}]')
            used_sources[item.citation_id] = item

    for item in evidence:
        if include_medicines and item.patient_entry_type == "medicine":
            lines.append(
                f"- Patient-entered and not clinician-verified: {item.text} [{item.citation_id}]"
            )
            used_sources[item.citation_id] = item

    return "\n".join(lines), list(used_sources.values())
