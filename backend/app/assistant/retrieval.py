from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.documents.models import Document, DocumentPage, PatientProfile
from app.history.models import DoctorVisit, Habit, HistoryEntry, PatientMedicine


@dataclass(frozen=True)
class Evidence:
    citation_id: str
    source_type: str
    document_id: int | None
    page_no: int | None
    patient_entry_type: str | None
    patient_entry_id: str | None
    label: str
    excerpt: str
    text: str
    source_date: date | None = None

    def render(self) -> str:
        if self.source_type == "DOCUMENT_EXTRACTED":
            source = f"document={self.label}; page={self.page_no}"
        else:
            source = f"patient_record={self.label}"
        if self.source_date:
            source += f"; date={self.source_date.isoformat()}"
        return (
            f"[{self.citation_id}] source_type={self.source_type}; {source}\n"
            f"{self.text}"
        )


def collect_whole_corpus(db: Session, patient_id: int) -> list[Evidence]:
    evidence: list[Evidence] = []
    pages = db.execute(
        select(Document, DocumentPage)
        .join(DocumentPage, DocumentPage.document_id == Document.id)
        .where(Document.patient_id == patient_id)
        .order_by(
            Document.document_date.asc().nulls_last(),
            Document.id,
            DocumentPage.page_no,
        )
    )
    for document, page in pages:
        text = page.text.strip()
        if not text:
            continue
        label = (document.title or "").strip() or (
            (document.original_filename or "").strip() or f"Document {document.id}"
        )
        evidence.append(
            Evidence(
                citation_id=f"E{len(evidence) + 1:03d}",
                source_type="DOCUMENT_EXTRACTED",
                document_id=document.id,
                page_no=page.page_no,
                patient_entry_type=None,
                patient_entry_id=None,
                label=label,
                excerpt=text[:1200],
                text=text,
                source_date=document.document_date,
            )
        )

    profile = db.scalar(select(PatientProfile).where(PatientProfile.id == patient_id))
    if profile:
        profile_facts = []
        if profile.full_name:
            profile_facts.append(f"Full name: {profile.full_name}.")
        if profile.date_of_birth:
            profile_facts.append(f"Date of birth: {profile.date_of_birth.isoformat()}.")
        elif profile.birth_year:
            profile_facts.append(f"Birth year: {profile.birth_year}.")
        _add_patient_evidence(
            evidence,
            "profile",
            str(profile.id),
            "Patient profile",
            " ".join(profile_facts),
        )

    for entry in db.scalars(
        select(HistoryEntry)
        .where(
            HistoryEntry.patient_id == patient_id,
            HistoryEntry.deleted_at.is_(None),
        )
        .order_by(HistoryEntry.id)
    ):
        details = [
            f"Type: {entry.kind}.",
            f"Title: {entry.title}.",
        ]
        if entry.details:
            details.append(f"Details: {entry.details}.")
        if entry.start_date:
            details.append(f"Start date: {entry.start_date.isoformat()}.")
        if entry.end_date:
            details.append(f"End date: {entry.end_date.isoformat()}.")
        _add_patient_evidence(
            evidence,
            "history",
            str(entry.id),
            f"Patient-entered {entry.kind}: {entry.title}",
            " ".join(details),
            source_date=entry.start_date or entry.end_date,
        )

    for medicine in db.scalars(
        select(PatientMedicine)
        .where(
            PatientMedicine.patient_id == patient_id,
            PatientMedicine.deleted_at.is_(None),
        )
        .order_by(PatientMedicine.id)
    ):
        details = [
            f"Patient-reported medicine: {medicine.name}.",
            f"Currently reported as taking: {'yes' if medicine.still_taking else 'no'}.",
        ]
        if medicine.strength:
            details.append(f"Strength as reported: {medicine.strength}.")
        if medicine.frequency:
            details.append(f"Frequency as reported: {medicine.frequency}.")
        _add_patient_evidence(
            evidence,
            "medicine",
            str(medicine.id),
            f"Patient-reported medicine: {medicine.name}",
            " ".join(details),
        )

    habit = db.scalar(select(Habit).where(Habit.patient_id == patient_id))
    if habit:
        for label, value in (
            ("Activity", habit.activity),
            ("Tobacco", habit.tobacco),
            ("Alcohol", habit.alcohol),
            ("Other lifestyle notes", habit.notes),
        ):
            if value:
                _add_patient_evidence(
                    evidence,
                    "habits",
                    str(habit.id),
                    f"Patient-entered lifestyle: {label}",
                    f"{label}: {value}",
                )

    for visit in db.scalars(
        select(DoctorVisit)
        .where(
            DoctorVisit.patient_id == patient_id,
            DoctorVisit.deleted_at.is_(None),
        )
        .order_by(DoctorVisit.visit_date, DoctorVisit.id)
    ):
        details = [
            f"Institution: {visit.institution_name}.",
            f"Doctor: {visit.doctor_name}.",
            f"Visit date: {visit.visit_date.isoformat()}.",
        ]
        if visit.follow_up_needed:
            details.append("Follow-up planned.")
            if visit.follow_up_date:
                details.append(f"Follow-up date: {visit.follow_up_date.isoformat()}.")
            if visit.follow_up_notes:
                details.append(f"Follow-up notes: {visit.follow_up_notes}.")
        _add_patient_evidence(
            evidence,
            "doctor_visit",
            str(visit.id),
            f"Patient-entered doctor visit: {visit.institution_name}",
            " ".join(details),
            source_date=visit.visit_date,
        )

    return evidence


def _add_patient_evidence(
    evidence: list[Evidence],
    entry_type: str,
    entry_id: str,
    label: str,
    text: str,
    source_date: date | None = None,
) -> None:
    if not text:
        return
    evidence.append(
        Evidence(
            citation_id=f"E{len(evidence) + 1:03d}",
            source_type="PATIENT_ENTERED",
            document_id=None,
            page_no=None,
            patient_entry_type=entry_type,
            patient_entry_id=entry_id,
            label=label,
            excerpt=text[:1200],
            text=f"Patient-entered record: {text}",
            source_date=source_date,
        )
    )


def format_sources(evidence: list[Evidence]) -> str:
    return "\n\n".join(item.render() for item in evidence)


def format_today(value: date | None = None) -> str:
    return (value or date.today()).isoformat()
