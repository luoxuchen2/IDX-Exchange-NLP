import csv
from pathlib import Path

from compliance_checker import ComplianceChecker
from submission_example import prepare_submission


def evaluate():
    checker = ComplianceChecker()
    repo_root = Path(__file__).resolve().parent.parent
    csv_path = repo_root / "processed" / "test_listings.csv"

    true_positives = 0
    false_positives = 0
    false_negatives = 0
    true_negatives = 0
    review_total = 0
    review_hits = 0
    expected_errors = 0

    with csv_path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            text = row["text"]
            label = row["label"]
            result = checker.check_listing(text)
            findings = result["violations"]
            flagged = not result["compliant"]

            for finding in findings:
                start, end = finding["start"], finding["end"]
                assert text[start:end] == finding["pattern"]

            if label == "violation":
                if flagged:
                    true_positives += 1
                else:
                    false_negatives += 1
                    print(f"False negative: {text}")

                if any(
                    finding["severity"] == "error"
                    and finding["category"] == row["category"]
                    for finding in findings
                ):
                    expected_errors += 1

            elif label == "clear":
                if flagged:
                    false_positives += 1
                    print(f"False positive: {text}")
                else:
                    true_negatives += 1

            elif label == "review":
                review_total += 1
                severities = {finding["severity"] for finding in findings}
                if severities == {"warning"}:
                    review_hits += 1
            else:
                raise ValueError(f"Unknown CSV label: {label}")

    recall = true_positives / (true_positives + false_negatives)
    precision = true_positives / (true_positives + false_positives)

    print("\nFair Housing evaluation")
    print(f"Known violations caught: {true_positives}/{true_positives + false_negatives}")
    print(f"Known violations with the expected error category: {expected_errors}")
    print(f"Neutral listings cleared: {true_negatives}/{true_negatives + false_positives}")
    print(f"Review examples routed correctly: {review_hits}/{review_total}")
    print(f"Recall: {recall:.2%}")
    print(f"Precision: {precision:.2%}")

    assert recall == 1.0
    assert precision > 0.80
    assert expected_errors == true_positives
    assert review_hits == review_total

    blocked = prepare_submission("Adults-only rental", "Wheelchair-accessible entry.")
    assert blocked["status"] == "needs_revision"
    assert [finding["field"] for finding in blocked["findings"]] == ["title", "description"]
    assert prepare_submission("Studio", "Perfect for singles.")["status"] == "needs_review"
    assert prepare_submission("Studio", "Step-free entry.")["status"] == "ready_to_publish"
    print("Submission workflow checks passed.")


if __name__ == "__main__":
    evaluate()