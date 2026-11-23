from compliance_checker import ComplianceChecker


checker = ComplianceChecker()


def prepare_submission(title, description):
    findings = []

    # Check the fields individually so match positions refer to the right field.
    for field, text in [("title", title), ("description", description)]:
        result = checker.check_listing(text)

        for finding in result["violations"]:
            findings.append({"field": field, **finding})

    severities = {finding["severity"] for finding in findings}

    if "error" in severities:
        status = "needs_revision"
    elif "warning" in severities:
        status = "needs_review"
    else:
        status = "ready_to_publish"

    return {"status": status, "findings": findings}


if __name__ == "__main__":
    examples = [
        ("Adults-only apartment", "Second-floor apartment with a balcony."),
        ("Studio apartment", "Perfect for singles, with on-site laundry."),
        ("Two-bedroom apartment", "Step-free entry and reserved parking."),
    ]

    for title, description in examples:
        result = prepare_submission(title, description)
        print(f"\n{title} → {result['status']}")

        for finding in result["findings"]:
            print(f"  {finding['field']} | {finding['severity']} | {finding['pattern']}")