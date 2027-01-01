from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.documents.models import Document, DocumentPage, Fact
from app.history.models import PatientMedicine
from app.medicines.schemas import (
    DocumentMedicine,
    MedicineComparison,
    MedicineDifference,
    MedicineListResponse,
    MedicineRecord,
    MedicineSource,
    StripCheckResponse,
    UnreviewedMedicineMention,
    UnreviewedMedicineSource,
)

_NAME_ACTION = re.compile(
    r"\s+(?:started|continued|stopped|discontinued|increased|decreased|reduced|"
    r"unchanged|course|prescribed)$",
    re.IGNORECASE,
)
_COURSE_DURATION = re.compile(r"\bfor\s+(\d+)\s+days?\b", re.IGNORECASE)
_REFERENCE_DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_PRESCRIPTION_CONTEXT = re.compile(
    r"\b(?:prescription|prescribed|new medicine|medicine dose|medication dose|"
    r"medicine|medicines|medication|medications|drug|drugs|rx)\b",
    re.IGNORECASE,
)
_MEDICINE_STRENGTH = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mcg|μg|mg|g|ml|mL|units?)\b(?!\s*/\s*(?:dL|L)\b)",
    re.IGNORECASE,
)
_STRENGTH = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(mcg|μg|mg|g|ml|mL|units?)\b",
    re.IGNORECASE,
)
_FREQUENCY = re.compile(
    r"\b(once|twice|three times|four times)\s+(?:a\s+)?(?:daily|day)\b"
    r"|\b(?:once|twice)\s+daily\b",
    re.IGNORECASE,
)
_ACTIVE_ACTIONS = {"continued", "increased", "decreased", "reduced", "unchanged"}
_CHECK_MESSAGE = (
    "This is an information check only; it does not tell you what to do. "
    "Please confirm medicine questions with your doctor or pharmacist."
)


def _normalize_name(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def _medicine_name(label: str) -> str | None:
    normalized = label.strip()
    normalized = re.sub(r"^patient[- ]reported\s+", "", normalized, flags=re.IGNORECASE)
    match = _NAME_ACTION.search(normalized)
    if match:
        normalized = normalized[: match.start()]
    return normalized.strip() or None


def _action(label: str, value: str) -> str:
    text = f"{label} {value}".casefold()
    if _COURSE_DURATION.search(text) and re.search(r"\bthen\s+stop\b", text):
        return "course"
    if re.search(r"\b(?:stopped|discontinued|do not take)\b", text):
        return "stopped"
    if re.search(r"\bincreased\b", text):
        return "increased"
    if re.search(r"\bdecreased\b", text):
        return "decreased"
    if re.search(r"\breduced\b", text):
        return "reduced"
    if re.search(r"\b(?:unchanged|no change)\b", text):
        return "unchanged"
    if re.search(r"\bcontinued\b|\bcontinue\b", text):
        return "continued"
    if re.search(r"\bstarted\b|\bprescribed\b", text):
        return "started"
    return "instruction"


def _reference_date(text: str) -> date | None:
    match = _REFERENCE_DATE.search(text)
    if match is None:
        return None
    try:
        return date.fromisoformat(match.group(1))
    except ValueError:
        return None


def _strength(value: str | None) -> str | None:
    if not value:
        return None
    match = _STRENGTH.search(value)
    if not match:
        return None
    amount = match.group(1)
    if "." in amount:
        amount = amount.rstrip("0").rstrip(".")
    unit = match.group(2).casefold().replace("μ", "u")
    return f"{amount} {unit}"


def _frequency(value: str | None) -> str | None:
    if not value:
        return None
    match = _FREQUENCY.search(value)
    return " ".join(match.group(0).casefold().split()) if match else None


def _different_regimen(first: str | None, second: str | None) -> bool:
    if not first or not second:
        return False
    first_strength = _strength(first)
    second_strength = _strength(second)
    if first_strength and second_strength and first_strength != second_strength:
        return True
    first_frequency = _frequency(first)
    second_frequency = _frequency(second)
    return bool(
        first_frequency
        and second_frequency
        and first_frequency != second_frequency
    )


def _is_carry_forward(fact: Fact) -> bool:
    text = f"{fact.label} {fact.value}"
    return (
        fact.statement_type == "clinician_instruction"
        and "continue all" in text.casefold()
        and _reference_date(text) is not None
    )


def _record(row: tuple[Fact, int, str, date | None, int]) -> MedicineRecord:
    fact, document_id, document_title, document_date, page_no = row
    return MedicineRecord(
        fact_id=fact.fact_id,
        label=fact.label,
        value=fact.value,
        unit=fact.unit,
        event_date=fact.event_date,
        action=_action(fact.label, fact.value),
        snippet=fact.snippet,
        statement_type=fact.statement_type,
        source=MedicineSource(
            fact_id=fact.fact_id,
            document_id=document_id,
            document_title=document_title,
            document_date=document_date,
            page_no=page_no,
        ),
    )


def _candidate_medicine_name(line: str, dose_start: int) -> str | None:
    name = line[:dose_start].strip()
    name = re.sub(r"^\s*\d+[.)]\s*", "", name)
    name = re.sub(
        r"^(?:rx|prescription)\s*[:=-]?\s*",
        "",
        name,
        flags=re.IGNORECASE,
    )
    name = re.sub(
        r"^(?:(?:new\s+)?(?:medicine|medication|drug)|dose|dosage)\s*[:=-]?\s*",
        "",
        name,
        flags=re.IGNORECASE,
    )
    name = re.sub(
        r"^(?:(?:rx|tab(?:let)?|cap(?:sule)?|pill)\.?\s+)+",
        "",
        name,
        flags=re.IGNORECASE,
    )
    name = re.sub(
        r"^(?:take|start|continue)\b(?:\s+(?:one|two|\d+))?"
        r"(?:\s+(?:tablet|capsule|pill)s?)?(?:\s+of)?\s+",
        "",
        name,
        flags=re.IGNORECASE,
    )
    name = name.strip(" .,:;=-")
    if not name or not re.search(r"[A-Za-z]", name) or len(name) > 100:
        return None
    return name


def _unreviewed_medicine_mentions(
    db: Session,
    patient_id: int,
    medicines: list[DocumentMedicine],
) -> list[UnreviewedMedicineMention]:
    rows = db.execute(
        select(
            DocumentPage,
            Document.id,
            Document.title,
            Document.document_date,
            Document.category,
        )
        .join(Document, DocumentPage.document_id == Document.id)
        .where(Document.patient_id == patient_id)
        .order_by(
            Document.document_date.desc().nullslast(),
            Document.id.desc(),
            DocumentPage.page_no,
        )
    ).all()
    reviewed_names_by_document: dict[int, set[str]] = defaultdict(set)
    for medicine in medicines:
        for record in (*medicine.instruction_history, *medicine.patient_reports):
            reviewed_names_by_document[record.source.document_id].add(
                _normalize_name(medicine.name)
            )

    mentions: list[UnreviewedMedicineMention] = []
    seen: set[tuple[int, int, str]] = set()
    for page, document_id, title, document_date, category in rows:
        if not (
            "prescription" in category.casefold()
            or _PRESCRIPTION_CONTEXT.search(page.text)
        ):
            continue
        for raw_line in page.text.splitlines():
            for segment in re.split(r"(?<=[.;])\s+", raw_line):
                line = " ".join(segment.split())
                for dose_match in _MEDICINE_STRENGTH.finditer(line):
                    name = _candidate_medicine_name(line, dose_match.start())
                    if name is None:
                        continue
                    normalized_name = _normalize_name(name)
                    key = (document_id, page.page_no, normalized_name)
                    if (
                        not normalized_name
                        or normalized_name in reviewed_names_by_document[document_id]
                        or key in seen
                    ):
                        continue
                    seen.add(key)
                    mentions.append(
                        UnreviewedMedicineMention(
                            name=name,
                            excerpt=line,
                            source=UnreviewedMedicineSource(
                                document_id=document_id,
                                document_title=title,
                                document_date=document_date,
                                page_no=page.page_no,
                            ),
                        )
                    )
    return mentions


def _build_medicines(
    db: Session,
    patient_id: int,
    today: date,
) -> list[DocumentMedicine]:
    rows = db.execute(
        select(
            Fact,
            DocumentPage.document_id,
            Document.title,
            Document.document_date,
            DocumentPage.page_no,
        )
        .join(DocumentPage, Fact.page_id == DocumentPage.id)
        .join(Document, DocumentPage.document_id == Document.id)
        .where(
            Fact.patient_id == patient_id,
            Document.patient_id == patient_id,
            Fact.category == "medicine",
            Fact.source_type == "DOCUMENT_EXTRACTED",
            Fact.review_status == "reviewed",
        )
        .order_by(Fact.event_date.asc().nullsfirst(), Fact.id.asc())
    ).all()

    grouped: dict[str, list[tuple[Fact, int, str, date | None, int]]] = defaultdict(list)
    display_names: dict[str, str] = {}
    carry_forwards: list[tuple[Fact, int, str, date | None, int]] = []
    for row in rows:
        fact = row[0]
        if _is_carry_forward(fact):
            carry_forwards.append(row)
            continue
        if fact.statement_type not in {
            "clinician_instruction",
            "patient_report_in_document",
            "patient_report",
        }:
            continue
        name = _medicine_name(fact.label)
        if name is None:
            continue
        key = _normalize_name(name)
        display_names.setdefault(key, name.strip().title())
        grouped[key].append(row)

    results: list[DocumentMedicine] = []
    for key, records in grouped.items():
        clinician_rows = [
            row for row in records if row[0].statement_type == "clinician_instruction"
        ]
        report_rows = [
            row
            for row in records
            if row[0].statement_type in {"patient_report_in_document", "patient_report"}
        ]
        latest_row = max(
            clinician_rows,
            key=lambda row: (row[0].event_date or date.min, row[0].id),
            default=None,
        )
        latest = _record(latest_row) if latest_row else None
        status_evidence = latest
        course_end_date = None
        instruction_conflict = False

        if latest_row is None:
            status = "uncertain"
        else:
            latest_fact = latest_row[0]
            latest_action = _action(latest_fact.label, latest_fact.value)
            latest_date = latest_fact.event_date
            same_date_instructions = [
                row
                for row in clinician_rows
                if row[0].event_date == latest_date
            ]
            latest_actions = {
                _action(row[0].label, row[0].value)
                for row in same_date_instructions
            }
            instruction_conflict = len(latest_actions) > 1 or any(
                _different_regimen(first[0].value, second[0].value)
                for index, first in enumerate(same_date_instructions)
                for second in same_date_instructions[index + 1 :]
            )
            if latest_action == "stopped":
                status = "discontinued"
            elif latest_action == "course":
                duration = _COURSE_DURATION.search(
                    f"{latest_fact.label} {latest_fact.value}"
                )
                if latest_fact.event_date is not None and duration:
                    try:
                        course_end_date = latest_fact.event_date + timedelta(
                            days=int(duration.group(1))
                        )
                    except OverflowError:
                        course_end_date = None
                status = "uncertain"
                if course_end_date is not None:
                    status = "historical" if today > course_end_date else "current"
            elif latest_action in _ACTIVE_ACTIONS:
                status = "current"
            else:
                status = "uncertain"
            if instruction_conflict:
                status = "uncertain"

            reference_date = None
            for carry_row in carry_forwards:
                carry_fact = carry_row[0]
                candidate_date = _reference_date(f"{carry_fact.label} {carry_fact.value}")
                if candidate_date is None:
                    continue
                latest_date = latest_fact.event_date
                carry_date = carry_fact.event_date
                if (
                    not instruction_conflict
                    and latest_action not in {"stopped", "course"}
                    and latest_date is not None
                    and latest_date <= candidate_date
                    and carry_date is not None
                    and carry_date > latest_date
                    and (reference_date is None or candidate_date > reference_date)
                ):
                    reference_date = candidate_date
                    status_evidence = _record(carry_row)
                    status = "current"

        patient_reports = [_record(row) for row in report_rows]
        needs_confirmation = instruction_conflict
        if latest is not None:
            latest_fact = latest_row[0] if latest_row else None
            latest_action = _action(latest.label, latest.value)
            for report in patient_reports:
                if (
                    latest_fact is None
                    or (
                        latest_fact.event_date is not None
                        and report.event_date is not None
                        and report.event_date < latest_fact.event_date
                    )
                ):
                    continue
                if latest_action == "stopped":
                    needs_confirmation = True
                elif (
                    latest_action == "course"
                    and course_end_date is not None
                    and report.event_date is not None
                    and report.event_date > course_end_date
                ):
                    needs_confirmation = True
                elif _different_regimen(report.value, latest.value):
                    needs_confirmation = True

        instruction_history = [
            _record(row) for row in clinician_rows
        ]
        results.append(
            DocumentMedicine(
                name=display_names[key],
                status=status,
                needs_confirmation=needs_confirmation,
                latest_instruction=latest,
                status_evidence=status_evidence,
                instruction_history=instruction_history,
                patient_reports=patient_reports,
                course_end_date=course_end_date,
            )
        )

    return sorted(results, key=lambda item: item.name.casefold())


def _compare_personal_medicines(
    medicines: list[DocumentMedicine],
    personal: list[PatientMedicine],
) -> MedicineComparison:
    active_documented = {
        _normalize_name(medicine.name): medicine
        for medicine in medicines
        if medicine.status == "current"
    }
    personal_by_name = {
        _normalize_name(medicine.name): medicine
        for medicine in personal
    }
    active_personal = {
        key: medicine for key, medicine in personal_by_name.items() if medicine.still_taking
    }
    missing: list[str] = []
    extra: list[str] = []
    different: list[MedicineDifference] = []

    for key, documented in active_documented.items():
        reported = personal_by_name.get(key)
        if reported is None:
            missing.append(documented.name)
            continue
        documented_value = documented.latest_instruction.value if documented.latest_instruction else None
        patient_value = " ".join(
            item for item in (reported.strength, reported.frequency) if item
        )
        documented_strength = _strength(documented_value)
        documented_frequency = _frequency(documented_value)
        patient_strength = _strength(reported.strength)
        patient_frequency = _frequency(reported.frequency)
        if (
            not reported.still_taking
            or _different_regimen(patient_value, documented_value)
        ):
            different.append(
                MedicineDifference(
                    name=documented.name,
                    patient_strength=reported.strength,
                    patient_frequency=reported.frequency,
                    patient_still_taking=reported.still_taking,
                    documented_strength=documented_strength,
                    documented_frequency=documented_frequency,
                    documented_status=documented.status,
                )
            )

    for key, reported in active_personal.items():
        if key not in active_documented:
            extra.append(reported.name)

    return MedicineComparison(
        missing=sorted(missing, key=str.casefold),
        extra=sorted(extra, key=str.casefold),
        different=sorted(different, key=lambda item: item.name.casefold()),
    )


def get_medicine_list(
    db: Session,
    patient_id: int,
    today: date | None = None,
) -> MedicineListResponse:
    medicines = _build_medicines(db, patient_id, today or date.today())
    personal = list(
        db.scalars(
            select(PatientMedicine)
            .where(
                PatientMedicine.patient_id == patient_id,
                PatientMedicine.deleted_at.is_(None),
            )
            .order_by(PatientMedicine.id)
        )
    )
    personal_by_name = {
        _normalize_name(item.name): item for item in personal
    }
    medicines = [
        medicine.model_copy(
            update={
                "needs_confirmation": medicine.needs_confirmation
                or _personal_record_conflicts(
                    medicine,
                    personal_by_name.get(_normalize_name(medicine.name)),
                )
            }
        )
        for medicine in medicines
    ]
    return MedicineListResponse(
        medicines=medicines,
        unreviewed_mentions=_unreviewed_medicine_mentions(db, patient_id, medicines),
        patient_medicines=personal,
        comparison=_compare_personal_medicines(medicines, personal),
    )


def check_medicine_strip(
    db: Session,
    patient_id: int,
    name: str,
    strength: str | None,
    today: date | None = None,
) -> StripCheckResponse:
    medicine_list = get_medicine_list(db, patient_id, today)
    medicine = next(
        (
            item for item in medicine_list.medicines
            if _normalize_name(item.name) == _normalize_name(name)
        ),
        None,
    )
    if medicine is None:
        verdict = "not_found"
    elif medicine.status == "discontinued":
        verdict = "stopped"
    elif medicine.status == "historical":
        verdict = "course_finished"
    elif medicine.status == "uncertain":
        verdict = (
            "current_check"
            if strength is not None and medicine.latest_instruction is not None
            else "strength_unknown"
        )
    elif strength is None or medicine.latest_instruction is None:
        verdict = "strength_unknown"
    else:
        latest_strength = _strength(medicine.latest_instruction.value)
        older_strengths = {
            parsed
            for item in medicine.instruction_history
            if item.fact_id != medicine.latest_instruction.fact_id
            if (parsed := _strength(item.value)) is not None
        }
        provided_strength = _strength(strength)
        if latest_strength is None or provided_strength is None:
            verdict = "strength_unknown"
        elif provided_strength == latest_strength:
            verdict = "current_check" if medicine.needs_confirmation else "current"
        elif provided_strength in older_strengths:
            verdict = "current_check" if medicine.needs_confirmation else "old_strength"
        else:
            verdict = "current_check"

    return StripCheckResponse(
        verdict=verdict,
        message=_CHECK_MESSAGE,
        medicine=medicine,
    )


def _personal_record_conflicts(
    medicine: DocumentMedicine,
    personal: PatientMedicine | None,
) -> bool:
    if personal is None:
        return False
    if medicine.status == "current" and not personal.still_taking:
        return True
    if medicine.status != "current" and personal.still_taking:
        return True
    if not personal.still_taking or medicine.latest_instruction is None:
        return False
    reported = " ".join(
        item for item in (personal.strength, personal.frequency) if item
    )
    return _different_regimen(reported, medicine.latest_instruction.value)
