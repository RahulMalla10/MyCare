import re
from collections.abc import Sequence

from app.assistant.retrieval import Evidence


_PATIENT_ENTRY_QUESTION = re.compile(
    r"\b(?:what did i (?:say|tell|enter)|what have i (?:said|told|entered)|"
    r"my daily habits|my lifestyle|my health history|my doctor visits)\b",
    re.IGNORECASE,
)
_PERSONAL_PROFILE_QUESTION = re.compile(
    r"\b(?:who am i|what(?:'s| is)\s+my\s+(?:name|personal details|profile|"
    r"date of birth|birth date|birthday|dob)|tell me\s+my\s+(?:name|personal details|"
    r"profile|date of birth|birth date|birthday|dob)|my personal details)\b",
    re.IGNORECASE,
)
_DOCUMENT_PATIENT = re.compile(
    r"\bPatient:\s*(?P<name>.+?)(?=\s+Age\s*:|\s+Sex\s*:|\s+Patient\s+(?:no|number)\b|$)",
    re.IGNORECASE | re.DOTALL,
)
_DOCUMENT_AGE = re.compile(r"\bAge\s*:\s*(?P<age>\d{1,3})\b", re.IGNORECASE)
_PROFILE_NAME = re.compile(
    r"\bFull name:\s*(?P<name>.+?)(?=\.\s|$)",
    re.IGNORECASE,
)


def patient_entry_answer(
    question: str,
    evidence: Sequence[Evidence],
) -> tuple[str, list[Evidence]] | None:
    if _PERSONAL_PROFILE_QUESTION.search(question):
        profiles = [item for item in evidence if item.patient_entry_type == "profile"]
        profile_text = " ".join(item.text for item in profiles)
        profile_name_match = _PROFILE_NAME.search(profile_text)
        profile_name = profile_name_match.group("name").strip() if profile_name_match else None
        people: dict[tuple[str, str | None], Evidence] = {}
        for item in evidence:
            if item.source_type != "DOCUMENT_EXTRACTED":
                continue
            name_match = _DOCUMENT_PATIENT.search(item.text)
            if not name_match:
                continue
            name = name_match.group("name").strip(" .,:;")
            age_match = _DOCUMENT_AGE.search(item.text)
            age = age_match.group("age") if age_match else None
            if name:
                people.setdefault((name, age), item)

        if not profiles and not people:
            return (
                "Your profile and uploaded documents do not contain personal details to show.",
                [],
            )

        lines = ["Personal details found in your records:"]
        sources: dict[str, Evidence] = {}
        if profiles:
            for item in profiles:
                details = item.text.removeprefix("Patient-entered record: ").strip()
                lines.append(f"- Saved profile: {details} [{item.citation_id}]")
                sources[item.citation_id] = item
        else:
            lines.append("- No name or date of birth is saved in your patient profile.")

        document_names = {name.casefold() for name, _ in people}
        for (name, age), item in people.items():
            age_text = f", age {age}" if age else ""
            lines.append(
                f"- Uploaded document identifies its patient as {name}{age_text} "
                f"[{item.citation_id}]."
            )
            sources[item.citation_id] = item

        if profile_name and any(name != profile_name.casefold() for name in document_names):
            lines.append(
                "The saved profile name and uploaded-document names differ. "
                "Please verify that these documents belong to you before relying on them."
            )
        lines.append("Profile details are patient-entered; document details come from the documents.")
        return "\n".join(lines), list(sources.values())

    if not _PATIENT_ENTRY_QUESTION.search(question):
        return None

    lowered_question = question.casefold()
    if re.search(r"\b(?:habits?|lifestyle|daily routine)\b", lowered_question):
        relevant = [item for item in evidence if item.patient_entry_type == "habits"]
    elif re.search(r"\b(?:history|allerg|condition|illness)\w*\b", lowered_question):
        relevant = [
            item for item in evidence
            if item.patient_entry_type in {"profile", "history"}
        ]
    elif re.search(r"\b(?:doctor visit|appointment|visit)\b", lowered_question):
        relevant = [item for item in evidence if item.patient_entry_type == "doctor_visit"]
    else:
        relevant = [item for item in evidence if item.source_type == "PATIENT_ENTERED"]

    if not relevant:
        return (
            "Your patient-entered records do not contain information that answers this question.",
            [],
        )

    lines = ["Patient-entered records related to your question:"]
    for item in relevant:
        date_text = f"{item.source_date.isoformat()}: " if item.source_date else ""
        lines.append(f'- {date_text}{item.label}: "{item.excerpt}" [{item.citation_id}]')
    lines.append("These entries are patient-entered and are not clinician-verified.")
    return "\n".join(lines), list(relevant)
