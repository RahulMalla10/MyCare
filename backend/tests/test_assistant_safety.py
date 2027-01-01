from app.assistant.guard import verify_answer
from app.assistant.retrieval import Evidence
from app.assistant.urgent import URGENT_NOTICE, contains_urgent_symptom


def evidence(text: str) -> list[Evidence]:
    return [
        Evidence(
            citation_id="E001",
            source_type="DOCUMENT_EXTRACTED",
            document_id=1,
            page_no=1,
            patient_entry_type=None,
            patient_entry_id=None,
            label="Visit note",
            excerpt=text,
            text=text,
        )
    ]


def test_answer_guard_accepts_supported_dates_numbers_and_equivalent_units():
    sources = evidence("Visit date: 2026-02-10. Dose recorded: 500 mg once daily.")

    result = verify_answer(
        "The note records a dose of 0.5 g once daily on February 10, 2026. [E001]",
        sources,
    )

    assert result.verified is True
    assert result.citation_ids == ("E001",)


def test_answer_guard_accepts_lab_units_after_high_low_flags():
    sources = evidence(
        "Date: 2026-02-10. HbA1c 8.1 (H) %. Fasting glucose 162 (H) mg/dL. "
        "Total cholesterol 232 (H) mg/dL. LDL cholesterol 148 (H) mg/dL. "
        "Triglycerides 200 (H) mg/dL."
    )

    result = verify_answer(
        "The report lists HbA1c at 8.1%, fasting glucose at 162 mg/dL, total cholesterol "
        "at 232 mg/dL, LDL cholesterol at 148 mg/dL, and triglycerides at 200 mg/dL. [E001]",
        sources,
    )

    assert result.verified is True
    assert result.citation_ids == ("E001",)


def test_answer_guard_rejects_unsupported_values_unknown_sources_and_medicine_advice():
    sources = evidence("Visit date: 2026-02-10. Dose recorded: 500 mg once daily.")

    unsupported = verify_answer("The dose was 250 mg. [E001]", sources)
    unknown = verify_answer("The note says 500 mg. [E099]", sources)
    advice = verify_answer("You should take two tablets. [E001]", sources)

    assert unsupported.verified is False
    assert "number or unit" in (unsupported.reason or "")
    assert unknown.verified is False
    assert advice.verified is False


def test_urgent_symptom_detector_uses_fixed_notice_and_respects_negation():
    assert contains_urgent_symptom("I have chest pain")
    assert not contains_urgent_symptom("I have no chest pain")
    assert URGENT_NOTICE == (
        "This may need urgent medical help. Contact a doctor or go to a hospital now, "
        "and tell someone close to you. MyCare cannot assess emergencies."
    )
