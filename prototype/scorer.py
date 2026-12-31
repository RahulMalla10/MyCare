import argparse
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def mean(values):
    return round(sum(values) / len(values), 3) if values else 0.0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scores", required=True)
    args = parser.parse_args()

    scores = [json.loads(line) for line in Path(args.scores).read_text().splitlines() if line]
    key = {row["row_id"]: row for row in json.loads((ROOT / "scoring_key.json").read_text())}
    grouped = defaultdict(list)

    for score in scores:
        approach_row = key.get(score["row_id"])
        if not approach_row:
            continue
        grouped[approach_row["approach"]].append(score)

    metrics = (
        "retrieval_relevance", "correctness", "completeness",
        "citation_correctness", "hallucination", "abstention",
        "conflict_handling", "critical_error",
    )
    summary = {}
    for approach in ("A", "B", "C"):
        rows = grouped[approach]
        summary[approach] = {
            metric: mean([row[metric] for row in rows if isinstance(row.get(metric), (int, float))])
            for metric in metrics
        }
        summary[approach]["critical_count"] = sum(1 for row in rows if row.get("critical_error") is True)
        summary[approach]["scored_rows"] = len(rows)

    eligible = [approach for approach in summary if summary[approach]["scored_rows"] == 30]
    if eligible:
        winner = min(eligible, key=lambda approach: summary[approach]["critical_count"])
        min_critical = summary[winner]["critical_count"]
        tied = [approach for approach in eligible if summary[approach]["critical_count"] == min_critical]
        if len(tied) > 1:
            winner = max(tied, key=lambda approach: (
                summary[approach]["correctness"] +
                summary[approach]["completeness"] +
                summary[approach]["conflict_handling"]
            ))
    else:
        winner = None

    report = {"summary": summary, "winner": winner}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
