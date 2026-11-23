import re


RACE_GROUPS = (
    r"white|black|african americans?|asians?|native americans?|"
    r"latinos?|latinas?|latinx|hispanics?"
)

RELIGIOUS_GROUPS = (
    r"christians?|jews?|jewish|muslims?|hindus?|"
    r"buddhists?|catholics?|atheists?|sikhs?"
)

NATIONAL_ORIGIN_GROUPS = (
    r"americans?|canadians?|mexicans?|chinese|indians?|"
    r"russians?|iranians?|syrians?|foreigners?|immigrants?"
)


def group_preference(groups):
    """Match wording such as 'no Asian applicants' or 'Christians only'."""
    group = rf"(?:{groups})"
    audience = r"(?:tenants?|renters?|buyers?|applicants?|residents?|households?|families|people)"

    return (
        rf"\bno\s+{group}(?:\s+{audience}\b|\b(?=\s*(?:[,.!?:/;]|$)))"
        rf"|\b{group}\s+(?:{audience}\s+)?"
        r"(?:only|preferred|need not apply|not welcome|not accepted)\b"
        rf"|\bonly\s+{group}\s+{audience}\b"
    )


# Each rule contains a category, severity, regex pattern, and editor message.
RULES = [
    (
        "familial", "error",
        r"\b(?:no\s+(?:children|kids|minors|babies|pregnant applicants)\b"
        r"(?!\s+(?:nearby|within|in the area)\b)|"
        r"adults?\s+only|no\s+(?:one|persons?|applicants?)\s+under\s+18|"
        r"no\s+families\s+with\s+(?:children|kids)|"
        r"child\s*free\s+(?:tenants?|renters?|residents?|households?)\s+(?:only|preferred)|"
        r"(?:children|kids|minors|families with children|pregnant applicants)\s+"
        r"(?:(?:are\s+)?not (?:allowed|welcome|accepted)|"
        r"will not be (?:allowed|welcome|accepted)|need not apply)|"
        r"(?:tenants|renters|applicants)\s+(?:must be|must have)\s+"
        r"(?:child\s*free|no children|no kids))\b",
        "Remove wording that excludes households with children or pregnant applicants.",
    ),
    (
        "disability", "error",
        r"\b(?:no\s+(?:wheelchairs?(?:\s+users?)?|"
        r"disabled\s+(?:tenants?|applicants?|renters?)|"
        r"(?:service|assistance|support) animals?)|"
        r"(?:wheelchair users?|disabled applicants?)\s+"
        r"(?:need not apply|not accepted|not welcome)|"
        r"must\s+be\s+able\s*bodied|able\s*bodied\s+(?:tenants?|applicants?)\s+only)\b",
        "Remove wording that excludes people with disabilities or assistance animals.",
    ),
    (
        "race", "error",
        group_preference(RACE_GROUPS),
        "Remove the race-based preference or restriction.",
    ),
    (
        "color", "error",
        group_preference(r"(?:light|dark)\s+skinned"),
        "Remove the skin-color preference or restriction.",
    ),
    (
        "religion", "error",
        group_preference(RELIGIOUS_GROUPS),
        "Remove the religious preference or restriction.",
    ),
    (
        "national_origin", "error",
        group_preference(NATIONAL_ORIGIN_GROUPS),
        "Remove the national-origin preference or restriction.",
    ),
    (
        "sex", "error",
        r"\b(?:(?:men|women|males?|females?)\s+"
        r"(?:(?:tenants?|renters?|applicants?|residents?)\s+)?"
        r"(?:only|preferred|need not apply)|"
        r"no\s+(?:men|women|male tenants|female tenants))\b",
        "Remove the sex-based preference or restriction.",
    ),
    (
        "familial", "warning",
        r"\b(?:(?:perfect|ideal|best|suitable)\s+for\s+(?:singles|adults|"
        r"(?:child\s*free\s+)?couples(?:\s+without\s+(?:children|kids))?)|"
        r"(?:not\s+suitable|unsuitable)\s+for\s+(?:kids|children|families)|"
        r"(?:55|62)(?:\s*\+|\s+and\s+over)"
        r"(?!\s+(?:units?|homes?|apartments?|acres|spaces)\b)|"
        r"(?:senior|age\s+restricted)\s+(?:housing|community))(?=\W|$)",
        "Review the household preference or verify the older-persons housing claim.",
    ),
    (
        "race", "warning",
        rf"\b(?:(?:predominantly\s+|mostly\s+)?(?:{RACE_GROUPS})|"
        r"ethnic|diverse|racially\s+diverse)\s+(?:neighbou?rhood|area|community)\b",
        "Review whether the demographic description could steer buyers or renters.",
    ),
    (
        "religion", "warning",
        rf"\b(?:{RELIGIOUS_GROUPS})\s+"
        r"(?:neighbou?rhood|community|area|building)\b(?!\s+cent(?:er|re)\b)",
        "Review whether the wording implies a religious preference.",
    ),
    (
        "national_origin", "warning",
        r"\b(?:must\s+be\s+(?:native\s+english\s+speakers?|"
        r"(?:a\s+)?(?:us|u\.s\.)\s+citizen)|"
        r"native\s+english\s+speakers?\s+(?:only|preferred)|"
        r"(?:us|u\.s\.)\s+citizens?\s+only)\b",
        "Review whether the requirement implies a national-origin preference.",
    ),
    (
        "disability", "info",
        r"\b(?:wheelchair\s+(?:accessible|access)|"
        r"step\s*free\s+(?:entry|entrance|access))\b",
        "Verify that the advertised accessibility feature is accurate.",
    ),
]

SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
DASHES_TO_SPACES = str.maketrans(dict.fromkeys("-‐‑‒–—−", " "))


class ComplianceChecker:
    def __init__(self):
        self.prohibited_patterns = [
            (category, severity, re.compile(pattern, re.IGNORECASE), message)
            for category, severity, pattern, message in RULES
        ]

    def check_listing(self, text):
        if not isinstance(text, str):
            raise TypeError("Listing text must be a string.")

        # One-for-one replacement keeps match positions aligned with the original.
        normalized_text = text.translate(DASHES_TO_SPACES)
        findings = []

        for category, severity, pattern, message in self.prohibited_patterns:
            for match in pattern.finditer(normalized_text):
                start, end = match.span()
                findings.append({
                    "category": category,
                    "severity": severity,
                    "pattern": text[start:end],
                    "message": message,
                    "start": start,
                    "end": end,
                })

        findings.sort(
            key=lambda finding: (
                SEVERITY_ORDER[finding["severity"]],
                finding["start"],
            )
        )

        return {
            "compliant": all(finding["severity"] == "info" for finding in findings),
            "violations": findings,
        }