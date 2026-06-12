"""
EligibilityFilter — addresses Section 6.4: citizenship/residency restrictions
buried in PhD vacancy ads.

"UK only", "home fees", "EU residents", "EEA nationals" buried in free text
must be extracted and checked against the student's citizenship.

We apply:
1. Pattern-matching heuristics on position description text
2. Country-level rules (e.g., UK "home fees" positions exclude non-settled)
3. A flag for human review on ambiguous cases

This filter does NOT hard-reject on ambiguity — it flags for downstream
scoring penalty to avoid discarding potentially valid opportunities.
"""

import re
from typing import Any
from ..utils.logger import get_logger

logger = get_logger(__name__)

# Patterns indicating eligibility restrictions
UK_HOME_ONLY = re.compile(
    r"\b(uk only|home fees only|home students only|"
    r"home fee status|uk home|settled status|uk resident|"
    r"indefinite leave to remain|british national|"
    r"uk national)\b",
    re.IGNORECASE,
)

EU_ONLY = re.compile(
    r"(eu only|eea only|eu national|eea national|"
    r"european union national|eligible to work in the eu|"
    r"eu resident|eu citizens only|"
    r"must be eu|must be eea|eea citizens only|"
    r"eu nationals only|eea nationals only)",
    re.IGNORECASE,
)

US_CITIZEN_ONLY = re.compile(
    r"(us citizen|u\.s\. citizen|us national|"
    r"us permanent resident|us citizenship required|"
    r"american citizen|citizenship required|"
    r"citizens or permanent residents)",
    re.IGNORECASE,
)

CITIZENSHIP_HINT = re.compile(
    r"\b(citizen|citizenship|nationality|national|permanent resident|"
    r"residency requirement|work authoriz)\b",
    re.IGNORECASE,
)

# Countries whose standard funding schemes are open to international students
INTERNATIONAL_FRIENDLY = {
    "USA",     # NSF, NIH RA/TA - generally open (except some fellowships)
    "Canada",  # NSERC - generally open
    "Germany", # DFG, DAAD - generally open
    "Australia",  # ARC - generally open
    "Netherlands", "Sweden", "Switzerland", "Singapore",
}


class EligibilityFilter:
    def filter(
        self,
        pi_records: list[dict[str, Any]],
        student_profile: dict[str, Any],
    ) -> list[dict[str, Any]]:
        citizenship = student_profile.get("citizenship", "India")
        target_countries = {
            c.upper() for c in student_profile.get("target_countries", [])
        }

        filtered = []
        for pi in pi_records:
            eligible, note = self._check_eligibility(pi, citizenship, target_countries)
            if eligible:
                if note:
                    pi["eligibility_note"] = note
                filtered.append(pi)
            else:
                logger.debug(f"Eligibility filtered '{pi['name']}': {note}")

        logger.info(
            f"Eligibility filter: {len(pi_records)} in → {len(filtered)} kept"
        )
        return filtered

    def _check_eligibility(
        self,
        pi: dict,
        citizenship: str,
        target_countries: set[str],
    ) -> tuple[bool, str]:
        country = pi.get("country", "").upper()

        # Collect all text to search for eligibility clues
        position_texts = []
        for linked in pi.get("linked_positions", []):
            position_texts.append(linked.get("description", ""))
        for grant in pi.get("grants", []):
            position_texts.append(str(grant))
        full_text = " ".join(position_texts)

        is_indian = citizenship.lower() in ["india", "indian"]
        is_uk_eligible = citizenship.lower() in [
            "uk", "british", "united kingdom", "settled", "eea"
        ]
        is_eu_eligible = citizenship.lower() in [
            "eu", "european", "eea", "germany", "france",
        ]

        # Hard reject: UK-home-only to non-UK student
        if UK_HOME_ONLY.search(full_text):
            if not is_uk_eligible:
                return False, "UK home-only position (ineligible)"
            return True, "UK home-only — student eligible"

        # Hard reject: EU-only to non-EU student
        if EU_ONLY.search(full_text):
            if not is_eu_eligible and is_indian:
                return False, "EU-nationals-only position (ineligible)"

        # Hard reject: US-citizen-only
        if US_CITIZEN_ONLY.search(full_text):
            if is_indian:
                return False, "US citizen/PR only position (ineligible)"

        # Citizenship mentioned but unclear — flag for review
        if CITIZENSHIP_HINT.search(full_text):
            return True, "⚠️ Citizenship/residency requirements mentioned — verify before applying"

        # Country-level: generally open
        if country in INTERNATIONAL_FRIENDLY or not country:
            return True, ""

        # Default: keep with no note
        return True, ""
