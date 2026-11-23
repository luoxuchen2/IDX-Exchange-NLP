# IDX-Exchange-NLP
# Week 9 Fair Housing Compliance

The checker screens the public title and description of a listing before
publication. It runs with the Python standard library.

## Fair Housing rules

The federal Fair Housing Act prohibits housing advertisements that indicate a
preference, limitation or discrimination based on race, color, religion, sex,
disability, familial status or national origin. Familial status includes
qualifying households with children under 18, pregnancy and people in the
process of obtaining legal custody of a child.
[42 U.S.C. § 3604](https://uscode.house.gov/us/usc/119-120/t42/s3604/) ·
[42 U.S.C. § 3602](https://www.govinfo.gov/content/pkg/USCODE-2024-title42/pdf/USCODE-2024-title42-chap45-subchapI-sec3602.pdf)

Describe the property's layout, amenities and location. For example, replace
“perfect for singles” with “studio apartment with in-unit laundry.” A claim
about older-persons housing needs review because the familial-status exemption
has specific eligibility requirements.
[24 C.F.R. § 100.75](https://www.govinfo.gov/content/pkg/CFR-2025-title24-vol1/xhtml/CFR-2025-title24-vol1-sec100-75.html) ·
[42 U.S.C. § 3607](https://uscode.house.gov/us/usc/119-136/t42/s3607/)

## Submission workflow

| Severity | Example | Action |
| --- | --- | --- |
| Error | No children | Keep the draft and require revision. |
| Warning | Perfect for singles | Hold the draft for review. |
| Info | Wheelchair-accessible entry | Highlight the feature for verification and allow publication. |

Call `prepare_submission(title, description)` before publishing. The example
returns `needs_revision`, `needs_review`, or `ready_to_publish`. The findings
identify which field and phrase triggered the check.

## Evaluation

Run `python evaluate.py` for the metrics and `python submission_example.py`
for the workflow demo.

Precision and recall use 32 synthetic known violations and 30 neutral
examples. Errors and warnings count as flagged listings. Informational
findings allow the listing to proceed. The 10 context-dependent examples
are evaluated separately for routing to review.
