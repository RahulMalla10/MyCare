import re
from collections.abc import Sequence
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.assistant.retrieval import Evidence
from app.documents.models import DocumentPage, Fact


_MEDICINE_WORD = re.compile(
    r"\b(?:medicine|medicines|medication|medications|drug|drugs|dose|doses|dosage|dosages|"
    r"prescription|prescriptions)\b",
    re.IGNORECASE,
)
_STOP_REQUEST = re.compile(r"\b(?:stopped|discontinued|finished|course)\b", re.IGNORECASE)
_LATEST_REQUEST = re.compile(
    r"\b(?:current|currently|now|latest|last|up.to.date|still taking|dose|dosage|strength|"
    r"recommendation|recommended|advised|instruction)\b",
    re.IGNORECASE,
)
_MEDICINE_LINE = re.compile(
    r"\b(?:\d+(?:\.\d+)?\s*(?:mg(?!/dL)|mcg|μg|µg|g|ml|mL|units?)|"
    r"once\s+(?:daily|a day)|twice\s+(?:daily|a day)|three times\s+daily)\b|"
    r"\b(?:tablet|tablets|capsule|capsules|prescribed|prescription|started|stopped|"
    r"discontinued|continue|increased|reduced|decreased|do not take|then stop)\b",
    re.IGNORECASE,
)
_MEDICINE_LINE_NOISE = re.compile(
    r"^(?:prescription|new medicine|medicine changes|medicine dose how often notes|continue)$|"
    r"^prescribed by\b|^\d+\s+tablets?,\s*\d+\s+repeats?\.?$",
    re.IGNORECASE,
)
_MEDICINE_ACTION_REQUEST = re.compile(
    r"\b(?:should|can|may|could|would|is it okay to|would it be safe to)\b"
    r".{0,100}\b(?:take|taking|start|stop|restart|resume|change|increase|decrease|"
    r"double|halve|skip|miss|adjust|come off)\b|"
    r"\bwhat\s+(?:medicine|medication|drug)\b.{0,80}\bto\s+take\b|"
    r"\bwhat\s+to\s+take\b",
    re.IGNORECASE,
)


def is_medicine_question(
    db: Session,
    patient_id: int,
    question: str,
    evidence: Sequence[Evidence],
) -> bool:
    if _MEDICINE_WORD.search(question):
        return True

    labels = db.scalars(
        select(Fact.label).where(
            Fact.patient_id == patient_id,
            Fact.category == "medicine",
            Fact.source_type == "DOCUMENT_EXTRACTED",
            Fact.review_status == "reviewed",
        )
    )
    for label in labels:
        name = _medicine_name(label)
        if name and re.search(
            rf"\b{re.escape(name)}\b", question, re.IGNORECASE
        ):
            return True

    return any(
        item.patient_entry_type == "medicine"
        and (name := _medicine_name(item.label.split(":")[-1]))
        and re.search(rf"\b{re.escape(name)}\b", question, re.IGNORECASE)
        for item in evidence
    )


def reviewed_medicine_facts(
    db: Session,
    patient_id: int,
    evidence: Sequence[Evidence],
    question: str,
) -> tuple[str, list[Evidence]]:
    pages = db.execute(
        select(Fact, DocumentPage.document_id, DocumentPage.page_no)
        .join(DocumentPage, Fact.page_id == DocumentPage.id)
        .where(
            Fact.patient_id == patient_id,
            Fact.category == "medicine",
            Fact.source_type == "DOCUMENT_EXTRACTED",
            Fact.review_status == "reviewed",
        )
        .order_by(Fact.event_date.asc().nullsfirst(), Fact.id)
    ).all()
    evidence_by_page = {
        (item.document_id, item.page_no): item
        for item in evidence
        if item.document_id is not None and item.page_no is not None
    }
    matched_names = {
        name
        for name in (
            *(_medicine_name(fact.label) for fact, _, _ in pages),
            *(
                _medicine_name(item.label.split(":")[-1])
                for item in evidence
                if item.patient_entry_type == "medicine"
            ),
        )
        if name and _matches_medicine_question(name, question)
    }
    if matched_names:
        selected_facts = [
            row for row in pages
            if _medicine_name(row[0].label) in matched_names
            or (
                row[0].label.casefold() == "may doses continued"
                and not any(
                    _medicine_name(medicine_fact.label) in matched_names
                    and re.search(
                        r"\b(?:stopped|discontinued)\b",
                        f"{medicine_fact.label} {medicine_fact.value} {medicine_fact.snippet}",
                        re.IGNORECASE,
                    )
                    for medicine_fact, _, _ in pages
                )
            )
        ]
        selected_facts.extend(
            row for row in _related_medicine_context(db, patient_id, matched_names)
            if row[0].category != "medicine"
        )
        selected_facts.sort(key=lambda row: (row[0].event_date or date.min, row[0].id))
    elif _STOP_REQUEST.search(question):
        selected_facts = [
            row for row in pages
            if re.search(
                r"\b(?:stopped|discontinued|stop|course|finished)\b",
                " ".join((row[0].label, row[0].value, row[0].snippet)),
                re.IGNORECASE,
            )
        ]
    elif _LATEST_REQUEST.search(question):
        latest_by_name: dict[str, tuple[Fact, int, int]] = {}
        other_records: list[tuple[Fact, int, int]] = []
        patient_report_facts: list[tuple[Fact, int, int]] = []
        for row in pages:
            fact = row[0]
            name = _medicine_name(fact.label)
            if fact.label.casefold() == "may doses continued":
                other_records.append(row)
            elif name and fact.statement_type == "clinician_instruction":
                latest_by_name[name] = row
            elif name and fact.statement_type == "patient_report_in_document":
                patient_report_facts.append(row)
            elif not name:
                other_records.append(row)
        selected_facts = sorted(
            [*latest_by_name.values(), *patient_report_facts, *other_records],
            key=lambda row: (row[0].event_date or date.min, row[0].id),
        )
    else:
        selected_facts = pages
    if not selected_facts and pages:
        selected_facts = pages

    include_patient_reports = not _STOP_REQUEST.search(question)
    if matched_names:
        selected_patient_reports = [
            item for item in evidence
            if item.patient_entry_type == "medicine"
            and _medicine_name(item.label.split(":")[-1]) in matched_names
        ]
    elif include_patient_reports:
        selected_patient_reports = [
            item for item in evidence if item.patient_entry_type == "medicine"
        ]
    else:
        selected_patient_reports = []

    lines = ["Reviewed medicine records, in date order:"]
    sources: dict[str, Evidence] = {}
    for fact, document_id, page_no in selected_facts:
        source = evidence_by_page.get((document_id, page_no))
        if source is None:
            continue
        event_date = fact.event_date.isoformat() if fact.event_date else "date not recorded"
        if fact.statement_type == "clinician_instruction":
            provenance = "Clinician instruction"
        elif fact.statement_type == "patient_report_in_document":
            provenance = "Patient report in a document; not a clinician instruction"
        elif fact.statement_type == "clinician_assessment":
            provenance = "Clinician assessment"
        elif fact.statement_type == "symptom":
            provenance = "Recorded symptom"
        else:
            provenance = "Other recorded information"
        lines.append(
            f'- {event_date}: {provenance}, {fact.label}; record excerpt: '
            f'"{fact.snippet}" [{source.citation_id}]'
        )
        sources[source.citation_id] = source

    patient_reports = selected_patient_reports
    if patient_reports:
        lines.append("Patient-entered medicine reports (not clinician-verified):")
        for item in patient_reports:
            lines.append(f"- {item.text} [{item.citation_id}]")
            sources[item.citation_id] = item

    if not any(fact.statement_type == "clinician_instruction" for fact, _, _ in selected_facts):
        lines.append("No reviewed clinician medicine instructions were found.")

    raw_records = raw_medicine_records(evidence, question)
    fact_source_ids = set(sources)
    if not selected_facts and not patient_reports:
        lines = ["Medicine-related text found in your documents (not independently reviewed):"]
    for item, passage in raw_records:
        if item.citation_id in fact_source_ids:
            continue
        event_date = item.source_date.isoformat() if item.source_date else "date not recorded"
        lines.append(
            f'- {event_date}: Medicine-related document text (not independently reviewed): '
            f'"{passage}" [{item.citation_id}]'
        )
        sources[item.citation_id] = item

    if not selected_facts and not patient_reports and not raw_records:
        return (
            "I couldn't find medicine-related information in the available document text or "
            "patient-entered records, so I can't identify the last documented recommendation. "
            "Please confirm your current medicines with a doctor or pharmacist.",
            [],
        )

    if _MEDICINE_ACTION_REQUEST.search(question):
        lines.insert(
            1,
            "I can't advise you to take, start, stop, restart, or change a medicine. "
            "These records are not instructions for what to do now; confirm with a doctor or pharmacist.",
        )

    lines.append(
        "These entries describe what the records say, not confirmation of what the user currently takes. "
        "Confirm the present regimen with a doctor or pharmacist."
    )
    return "\n".join(lines), list(sources.values())


def raw_medicine_records(
    evidence: Sequence[Evidence],
    question: str,
) -> list[tuple[Evidence, str]]:
    records: list[tuple[Evidence, str]] = []
    for item in evidence:
        if (
            item.source_type != "DOCUMENT_EXTRACTED"
            or re.search(
                r"\b(?:lab(?:oratory)? report|vaccination record|vaccine record)\b",
                item.label,
                re.IGNORECASE,
            )
        ):
            continue
        patient_reported_medicines = False
        for raw_line in item.text.splitlines():
            passage = re.sub(r"\s+", " ", raw_line).strip()
            if re.match(r"^regular medicines\b", passage, re.IGNORECASE):
                patient_reported_medicines = True
                continue
            if patient_reported_medicines and re.match(
                r"^(?:medicine\s+dose\b|no changes?\b|new medicine\b)",
                passage,
                re.IGNORECASE,
            ):
                patient_reported_medicines = False
            if (
                not passage
                or _MEDICINE_LINE_NOISE.search(passage)
                or not _MEDICINE_LINE.search(passage)
            ):
                continue
            if patient_reported_medicines:
                passage = f"Patient-reported and not checked against records: {passage}"
            if _STOP_REQUEST.search(question) and not re.search(
                r"\b(?:stopped|discontinued|stop|finished|course)\b",
                passage,
                re.IGNORECASE,
            ):
                continue
            records.append((item, passage))

    if not records:
        return []
    if _LATEST_REQUEST.search(question):
        latest_date = max(
            (item.source_date for item, _ in records if item.source_date),
            default=None,
        )
        if latest_date:
            records = [
                (item, passage)
                for item, passage in records
                if item.source_date == latest_date
            ]
    return records[-12:]


def _medicine_name(label: str) -> str:
    parts = label.casefold().split()
    if not parts:
        return ""
    if parts[0] == "patient-reported":
        return parts[1] if len(parts) > 1 else ""
    if parts[0] in {"may", "the", "medicine", "medication", "drug"}:
        return ""
    return parts[0]


def _matches_medicine_question(name: str, question: str) -> bool:
    if re.search(rf"\b{re.escape(name)}\b", question, re.IGNORECASE):
        return True
    return name.endswith("statin") and re.search(
        r"\b(?:cholesterol|lipid|statin)\b", question, re.IGNORECASE
    ) is not None


def _related_medicine_context(
    db: Session,
    patient_id: int,
    medicine_names: set[str],
) -> list[tuple[Fact, int, int]]:
    facts = db.execute(
        select(Fact, DocumentPage.document_id, DocumentPage.page_no)
        .join(DocumentPage, Fact.page_id == DocumentPage.id)
        .where(
            Fact.patient_id == patient_id,
            Fact.source_type == "DOCUMENT_EXTRACTED",
            Fact.review_status == "reviewed",
        )
        .order_by(Fact.event_date.asc().nullsfirst(), Fact.id)
    ).all()
    return [
        row
        for row in facts
        if any(
            re.search(
                rf"\b{re.escape(name)}\b",
                f"{row[0].label} {row[0].value} {row[0].snippet}",
                re.IGNORECASE,
            )
            for name in medicine_names
        )
    ]
