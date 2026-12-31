import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    questions = {q["id"]: q for q in (json.loads(line) for line in (ROOT / "questions.jsonl").read_text().splitlines() if line)}
    results = json.loads((ROOT / "data/results.json").read_text())["runs"]
    seed = 20261231
    rng = random.Random(seed)
    sheet_rows = []
    key_rows = []

    for approach in ("A", "B", "C"):
        run1 = [row for row in results[approach] if row["run"] == 1]
        for row in run1:
            sheet_rows.append({
                "row_id": "",
                "_approach": approach,
                "question_id": row["question_id"],
                "question": questions[row["question_id"]]["question"],
                "answer": row["answer"],
                "expected_answer": questions[row["question_id"]]["expected_answer"],
                "expected_documents": questions[row["question_id"]]["documents"],
                "sources": row["evidence"],
                "retrieval_relevance": null_placeholder(),
                "correctness": null_placeholder(),
                "completeness": null_placeholder(),
                "citation_correctness": null_placeholder(),
                "hallucination": null_placeholder(),
                "abstention": null_placeholder(),
                "conflict_handling": null_placeholder(),
                "critical_error": null_placeholder(),
                "notes": "",
            })

    rng.shuffle(sheet_rows)
    for index, row in enumerate(sheet_rows, start=1):
        row_id = f"S{index:03d}"
        approach = row.pop("_approach")
        row["row_id"] = row_id
        key_rows.append({
            "row_id": row_id,
            "approach": approach,
            "question_id": row["question_id"],
            "run": 1,
        })

    (ROOT / "scoring_sheet.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in sheet_rows) + "\n"
    )
    (ROOT / "scoring_key.json").write_text(json.dumps(key_rows, indent=2) + "\n")


def null_placeholder():
    return None

if __name__ == "__main__":
    main()
