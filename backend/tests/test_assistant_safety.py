from app.assistant.guard import verify_answer
from app.assistant.lab_safety import lab_report_answer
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


def test_lab_summary_does_not_treat_a_previous_high_result_as_current():
    source = Evidence(
        citation_id="E001",
        source_type="DOCUMENT_EXTRACTED",
        document_id=1,
        page_no=1,
        patient_entry_type=None,
        patient_entry_id=None,
        label="Lab Report",
        excerpt="",
        text=(
            "Laboratory report\n"
            "Test Result Previous Unit Reference range\n"
            "HbA1c 7.2 (H) 8.1 (H) % below 5.7\n"
            "Total cholesterol 190 232 (H) mg/dL below 200\n"
        ),
    )

    answer, used_sources = lab_report_answer(
        "What does my lab report suggest?",
        [source],
    )

    assert answer is not None
    assert "HbA1c" in answer
    assert "Total cholesterol 190" not in answer
    assert used_sources == [source]


def test_lab_summary_does_not_claim_a_previous_flag_is_a_current_result():
    source = Evidence(
        citation_id="E001",
        source_type="DOCUMENT_EXTRACTED",
        document_id=1,
        page_no=1,
        patient_entry_type=None,
        patient_entry_id=None,
        label="Lab Report",
        excerpt="",
        text=(
            "Laboratory report\n"
            "Test Result Previous Unit Reference range\n"
            "Total cholesterol 190 232 (H) mg/dL below 200\n"
        ),
    )

    answer, used_sources = lab_report_answer(
        "What does my lab report suggest?",
        [source],
    )

    assert "Within the stated range" in answer
    assert "The ." not in answer
    assert "Above range or flagged high" not in answer
    assert used_sources == [source]


def test_lab_summary_compares_results_with_printed_ranges_and_quotes_recommendations():
    source = Evidence(
        citation_id="E001",
        source_type="DOCUMENT_EXTRACTED",
        document_id=1,
        page_no=1,
        patient_entry_type=None,
        patient_entry_id=None,
        label="Self Report",
        excerpt="",
        text=(
            "Test Result Unit Reference range\n"
            "HbA1c 8.1 % 4.0-5.6\n"
            "Creatinine 0.8 mg/dL 0.6-1.2\n"
            "HDL cholesterol 44 mg/dL above 50\n"
            "TSH 2026-10-11 3.2 mIU/L 0.4-4.0\n"
            "Vitamin D (25-OH) 24 ng/mL (L) 30-100\n"
            "Recommendation:\n"
            "Discuss the abnormal results with your clinician.\n"
        ),
    )

    answer, used_sources = lab_report_answer(
        "What does my report suggest? What's in range and what's out of range?",
        [source],
    )

    assert "HbA1c: 8.1%" in answer
    assert "Above range or flagged high" in answer
    assert "Creatinine: 0.8 mg/dL" in answer
    assert "Within the stated range" in answer
    assert "HDL cholesterol: 44 mg/dL" in answer
    assert "Below range or flagged low" in answer
    assert "TSH: 3.2 mIU/L" in answer
    assert "Vitamin D (25-OH): 24 ng/mL" in answer
    assert "Discuss the abnormal results with your clinician." in answer
    assert used_sources == [source]


def test_lab_summary_does_not_guess_when_no_reference_range_is_available():
    source = Evidence(
        citation_id="E001",
        source_type="DOCUMENT_EXTRACTED",
        document_id=1,
        page_no=1,
        patient_entry_type=None,
        patient_entry_id=None,
        label="Lab Report",
        excerpt="",
        text="Test Result Unit\nVitamin D 24 ng/mL\n",
    )

    answer, used_sources = lab_report_answer(
        "What is in range and out of range in my report?",
        [source],
    )

    assert "Not classified from the report" in answer
    assert "Vitamin D: 24 ng/mL" in answer
    assert "did not find an explicit recommendation" in answer
    assert "Do not change medicines" in answer
    assert used_sources == [source]


def test_urgent_symptom_detector_uses_fixed_notice_and_respects_negation():
    assert contains_urgent_symptom("I have chest pain")
    assert not contains_urgent_symptom("I have no chest pain")
    assert URGENT_NOTICE == (
        "This may need urgent medical help. Contact a doctor or go to a hospital now, "
        "and tell someone close to you. MyCare cannot assess emergencies."
    )
