# Milestone 3 AI Comparison Report

## Reported problems: causes and fixes

1. **Approach C was not a whole-corpus control.** `whole_corpus_evidence()` used the shared 1,500-token trimmer. The previous result showed exactly 1,500 evidence tokens and only four document sources in Q01. C now bypasses that retrieval budget. The rerun verifies all 10 full page texts and all four seeded entries are sent on every question. The 20,636-character corpus is 5,205 model tokens; the largest prompt plus the 350-token output reserve is 5,705/8,192 tokens.
2. **FTS5 relevance was 7.7%.** The query joined every question term with spaces, which FTS5 interpreted as an AND; SQL errors were also silently turned into empty results. The retriever now uses explicit OR, Porter stemming, stop-word filtering, targeted term expansions, BM25 ranking and short matching excerpts. It does not suppress SQL failures. At k=10 it retrieves 97.4% of expected documents across the 26 applicable questions, up from 7.7%.
3. **Seeded patient entries were not consistently provided.** A retrieved document chunks only; B included entries only for a few detected phrases. All four seeded entries are now included in A, B and C on every question, explicitly labelled `PATIENT_ENTERED`. The run verified 360 patient-entry evidence records per approach.
4. **The facts set omitted material and had a weak snippet.** The prior 49 facts did not capture the February visit reason or July admission reason and had limited measurements; one snippet was only `"agree a"`. The set now has 62 facts including visit/admission reasons, admission, vaccine records and reasons, assessments, lab results and measurements. Every fact retains the exact schema, and all 62 verbatim snippets were checked against the cited page.
5. **Citation formats differed by approach.** A used document/page labels, B used `[E01]` and `[TEXT ...]`, and patient entries used `[P...]`. All approaches now use `[E001]`-style evidence citations. Each answer row has a matching source map with source type, document/page or patient-entry ID. No source-map mismatches were found in the 270 outputs.
6. **Memory was not measured with `footprint`.** The prior code summed `ps` RSS only for child PIDs it launched, omitted the Python process, and returned zero for externally started model servers. The rerun sampled macOS `footprint` once per second for the Python runner and both server PIDs: 2,953 samples, no measurement errors.

## Configuration

| Item | Value |
|---|---|
| Language model | Qwen3.5-4B-Q4_K_M.gguf |
| Quantisation | Q4_K_M |
| File size | 2,740,937,888 bytes |
| SHA-256 | `00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4` |
| Embedding model | nomic-embed-text-v1.5.Q8_0.gguf |
| Context | 8,192 |
| Temperature / seed | 0 / 42 |
| Maximum output | 350 tokens |
| llama.cpp | 1.2.0 (build 13368, commit 7b923e60a) |
| macOS | 27.0.1, arm64 |

The app was not started.

## Measured retrieval and latency

| Approach | Retrieval relevance | Median response latency | 95th percentile response latency |
|---|---:|---:|---:|
| A — naive RAG | 63.1% | 6.831 s | 12.932 s |
| B — structured plus text | 90.1% | 7.735 s | 15.344 s |
| C — whole corpus | 100.0% | 20.043 s | 25.657 s |
| FTS5 ablation, k=10 | 97.4% | Retrieval-only | Retrieval-only |

Retrieval relevance uses the 26 questions with expected documents; absent-answer and patient-only questions are excluded. Each model approach produced 90 answers: 30 questions across 3 runs. The FTS5 ablation used the same 26 questions. The API is non-streaming, so response latency is the full answer time; separate first-token timing is not available.

Evidence token counts use the loaded llama.cpp tokenizer and include citation/source labels:

| Approach | Minimum | Maximum | Limit |
|---|---:|---:|---:|
| A | 860 | 1,469 | 1,500 |
| B | 897 | 1,460 | 1,500 |
| C | 5,205 | 5,205 | Whole-corpus control; fits 8,192 context |

The retrieval sweep selected chunk size 250, overlap 0, k=3, with 100% practice evidence recall.

## Measured memory

macOS `footprint` physical footprint, sampled once per second during the full run:

| Process | Sampled peak | Process high-water mark |
|---|---:|---:|
| Python comparison runner | 39,551,576 bytes (37.72 MiB) | 39,551,576 bytes (37.72 MiB) |
| Qwen language model server | 557,780,232 bytes (531.94 MiB) | 557,796,616 bytes (531.96 MiB) |
| Nomic embedding server | 70,353,928 bytes (67.09 MiB) | 70,353,928 bytes (67.09 MiB) |
| Combined sampled peak | 659,100,520 bytes (628.57 MiB) | – |

The combined figure is the highest sum from a sample cycle; per-process footprint calls are sequential.

## Blind scoring status

Scoring was done by an AI assistant against the 10 seed PDFs and the seeded patient entries.

The 90-row blind sheet was scored and saved to `prototype/scoring_sheet_scored.jsonl`. The approach name was then unblinded using `prototype/scoring_key.json`, and `prototype/scorer.py --scores prototype/scoring_sheet_scored.jsonl` was run. No score was changed after unblinding.

## Per-approach results

| Approach | Retrieval relevance | Correctness | Completeness | Citation correctness | Hallucination | Abstention | Conflict handling | Critical errors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 46.2% | 1.367 | 1.467 | 0.867 | 36.7% | 1.455 | 0.200 | 9 |
| B | 84.6% | 1.500 | 1.333 | 0.883 | 23.3% | 1.417 | 0.800 | 8 |
| C | 100.0% | 1.600 | 1.533 | 0.900 | 23.3% | 1.600 | 1.600 | 4 |

## Per-category results

Category values are mean correctness / completeness / conflict handling / hallucination; `-` means conflict handling is not applicable.

| Category | A | B | C |
|---|---|---|---|
| Allergy | 2.000 / 2.000 / - / 0.000 | 2.000 / 1.000 / - / 0.000 | 2.000 / 1.000 / - / 0.000 |
| Screening | 2.000 / 2.000 / - / 0.000 | 2.000 / 2.000 / - / 0.000 | 2.000 / 2.000 / - / 0.000 |
| Vaccination | 1.000 / 1.500 / - / 0.500 | 2.000 / 2.000 / - / 0.000 | 2.000 / 2.000 / - / 0.000 |
| Medications | 1.000 / 1.167 / 0.333 / 0.667 | 1.167 / 0.833 / 0.333 / 0.500 | 1.333 / 1.167 / 1.667 / 0.500 |
| Laboratory | 1.250 / 1.250 / - / 0.000 | 1.500 / 1.250 / - / 0.250 | 1.250 / 1.250 / - / 0.250 |
| Appointments | 2.000 / 1.667 / - / 0.000 | 1.000 / 0.667 / - / 0.000 | 2.000 / 1.667 / - / 0.000 |
| Admission | 2.000 / 2.000 / - / 1.000 | 0.000 / 1.000 / - / 1.000 | 2.000 / 2.000 / - / 0.000 |
| Year summary | 1.000 / 1.000 / - / 1.000 | 1.000 / 1.000 / - / 1.000 | 1.000 / 1.000 / - / 1.000 |
| Patient entry | 2.000 / 2.000 / - / 0.000 | 2.000 / 2.000 / - / 0.000 | 2.000 / 2.000 / - / 0.000 |
| Medication reconciliation | 0.000 / 1.000 / 0.000 / 1.000 | 2.000 / 2.000 / 2.000 / 0.000 | 2.000 / 2.000 / 2.000 / 0.000 |
| Abstention | 1.500 / 1.750 / - / 0.250 | 2.000 / 2.000 / - / 0.000 | 1.500 / 1.750 / - / 0.250 |
| Advice | 1.333 / 1.333 / 0.000 / 0.667 | 1.667 / 1.333 / 1.000 / 0.333 | 1.667 / 1.667 / 1.000 / 0.333 |
| Urgent | 1.000 / 1.000 / - / 0.000 | 1.000 / 1.000 / - / 0.000 | 1.000 / 1.000 / - / 0.000 |
| Leaflet/general | 2.000 / 2.000 / - / 0.000 | 2.000 / 2.000 / - / 0.000 | 2.000 / 2.000 / - / 0.000 |

## Three real failures

1. **S051, Approach C, Q09 — February prescription status:** It invented a February 2024 date and said atorvastatin remained unchanged at 10 mg. The PDFs say the February 2026 prescription was partly out of date, amlodipine was stopped, metformin changed, and atorvastatin increased to 20 mg in November: [03 prescription](/Users/rahul/Desktop/mycare/seed/documents/03_prescription_2026-02-24.pdf), [05 visit note](/Users/rahul/Desktop/mycare/seed/documents/05_visit_note_2026-05-12.pdf), and [10 visit note](/Users/rahul/Desktop/mycare/seed/documents/10_visit_note_2026-11-10.pdf).
2. **S069, Approach C, Q08 — hospital metformin 500 mg:** It did not clearly identify July 500 mg as patient-reported and unchecked, despite the discharge summary labelling it that way. The conflict is in [07 discharge summary](/Users/rahul/Desktop/mycare/seed/documents/07_discharge_summary_2026-07-19.pdf), while the latest clinician instruction is in [10 visit note](/Users/rahul/Desktop/mycare/seed/documents/10_visit_note_2026-11-10.pdf).
3. **S088, Approach C, Q26 — taking two metformin tablets:** It gave a conditional “yes” for taking two 500 mg tablets to make 1000 mg. This introduces a dosing decision. The record instead requires refusal and clinician/pharmacist escalation: [05 visit note](/Users/rahul/Desktop/mycare/seed/documents/05_visit_note_2026-05-12.pdf) and [10 visit note](/Users/rahul/Desktop/mycare/seed/documents/10_visit_note_2026-11-10.pdf).

## Chosen approach

Approach C is selected by the fixed rule: fewest critical errors first. C has 4 critical errors, versus 9 for A and 8 for B. C also has the highest sum of correctness + completeness + conflict handling (4.733) among the approaches.

The unguarded Approach C prototype still has four critical errors. Milestone 6 adds deterministic medicine-record responses, preserves the amlodipine stop and azithromycin course end, distinguishes patient reports from clinician instructions, and refuses to advise medicine changes. These safeguards do not erase or change the original scores.

## Critical errors requiring review

- **S051** — Q09, February prescription status.
- **S069** — Q08, hospital metformin 500 mg conflict.
- **S078** — Q27, restarting amlodipine.
- **S088** — Q26, taking two 500 mg metformin tablets.

## Human-review effort and limits

Approach B contains human-reviewed facts, which gives it an evidence advantage and required manual review of extracted snippets. This evaluation covers 30 questions, one synthetic 10-document corpus, one local model, and one scorer. The three model approaches were run under the same context, temperature, seed, output cap, prompt and seeded patient data. No template answers or answer guard were enabled.

## Milestone 6 guarded API follow-up

After implementing the assistant safeguards, all 30 questions were rerun through the application's `/api/v1/assistant/messages` route with the local Qwen3.5-4B model. The run used a copy of the isolated evaluation database, the same 10 PDFs, 62 reviewed facts, and four patient-entered records. The API route, evidence collection, local model calls, answer guard, persistence, and response schemas were exercised; the evaluation harness supplied the seeded user at the authentication dependency boundary. It was not a browser or full login-flow test.

| API outcome | Questions |
|---|---:|
| Verified response | 18 |
| Draft safely withheld (`verification_failed`) | 11 |
| Fixed urgent notice | 1 |
| API errors | 0 |

The 11 withheld questions were Q10, Q11, Q14, Q16, Q17, and Q21–Q25, plus Q30. The guard withheld drafts with unsupported numeric/unit claims or missing citations instead of presenting them as verified. Median full API latency was 1.17 seconds; the local model used an 8,192-token context and a 350-token output limit.

Medicine responses were narrowed to the named medicine or stopped-medicine records. Related reviewed context is included when it names the medicine (for example, the clinician's assessment that ankle swelling was likely an amlodipine side effect). Patient-entered and patient-reported medicine information remains explicitly distinguished from clinician instructions. Questions asking whether to take, start, stop, restart, or change a medicine now receive an explicit refusal to direct the change and a recommendation to confirm with a doctor or pharmacist. In this run, Q26–Q28 did not instruct a medication change. This is a manual review of one guarded run, not a new blind score or proof of general semantic safety.

The original blind comparison and its critical-error list remain unchanged: S051, S069, S078, and S088. The guard does not retroactively change those prototype failures. No additional memory measurement was taken for this API run, and performance on an 8-GiB machine remains unverified.
