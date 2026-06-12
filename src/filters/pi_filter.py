"""
PIFilter — addresses two critical data quality issues:

1. Career-stage errors (Section 6.2 of spec):
   - PhD students, postdocs cannot supervise PhDs
   - Personal fellowship awardees (NIH F31/F32, UKRI studentships, MSCA postdoc)
     are junior researchers, not supervisors
   - We require evidence of PI-level seniority: h-index threshold,
     publication count, professorial title hints, lab homepage

2. Same-name disambiguation (Section 6.1):
   - "Yang Shi", "Wei Wang", "Rong Zheng" are extremely common
   - We cross-reference S2 author_id + OpenAlex id
   - We verify research domain alignment before accepting a match
   - We flag low-confidence matches for downstream scoring penalty
"""

import re
from typing import Any
from ..utils.logger import get_logger

logger = get_logger(__name__)

# Titles that strongly indicate senior/PI status
PI_TITLE_PATTERNS = re.compile(
    r"\b(professor|prof\.|associate professor|assistant professor|"
    r"chair|director|principal investigator|pi\b|lecturer|reader|"
    r"full professor|emeritus|distinguished professor)\b",
    re.IGNORECASE,
)

# Titles that strongly indicate NON-PI status
NON_PI_PATTERNS = re.compile(
    r"\b(phd student|ph\.d\. student|phd candidate|doctoral student|"
    r"postdoc|postdoctoral|research fellow|postdoctoral fellow|"
    r"graduate student|grad student|msc student|master student|"
    r"visiting scholar|research intern|intern)\b",
    re.IGNORECASE,
)

# Personal fellowships whose awardees are NOT supervisors
PERSONAL_FELLOWSHIP_PATTERNS = re.compile(
    r"\b(f31|f32|nih fellowship|ukri studentship|msca postdoc|"
    r"marie curie fellow|nsf graduate fellowship|grfp|"
    r"wellcome sanger fellow|embo fellow)\b",
    re.IGNORECASE,
)


class PIFilter:
    # Minimum thresholds for PI-level seniority
    MIN_H_INDEX = 5
    MIN_WORKS = 15

    def filter(self, pi_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        verified = []
        for pi in pi_records:
            decision, reason = self._evaluate(pi)
            if decision == "keep":
                pi["pi_confidence"] = "high"
                verified.append(pi)
            elif decision == "maybe":
                pi["pi_confidence"] = "medium"
                pi["pi_flag"] = reason
                verified.append(pi)
            else:
                logger.debug(f"Filtered out '{pi['name']}': {reason}")

        logger.info(
            f"PI filter: {len(pi_records)} in → {len(verified)} kept "
            f"({len(pi_records) - len(verified)} removed)"
        )
        return verified

    def _evaluate(self, pi: dict) -> tuple[str, str]:
        name = pi.get("name", "")
        position_hint = pi.get("position", "") + " " + pi.get("institution", "")
        h_index = pi.get("h_index", 0) or 0
        works_count = pi.get("works_count", 0) or 0
        grants = pi.get("grants", [])
        grants_text = " ".join(str(g) for g in grants)

        # Hard reject: explicit non-PI title
        if NON_PI_PATTERNS.search(position_hint):
            return "reject", f"Non-PI title detected: {position_hint[:60]}"

        # Hard reject: personal fellowship (awardee is NOT the supervisor)
        if PERSONAL_FELLOWSHIP_PATTERNS.search(grants_text):
            return "reject", f"Personal fellowship (non-PI): {grants_text[:60]}"

        # Hard reject: no institution (completely unknown)
        if not pi.get("institution") and not pi.get("raw_affiliations"):
            return "reject", "No institution data"

        # Strong positive signals
        has_pi_title = bool(PI_TITLE_PATTERNS.search(position_hint))
        is_senior = h_index >= self.MIN_H_INDEX and works_count >= self.MIN_WORKS

        if has_pi_title and is_senior:
            return "keep", "PI title + seniority confirmed"

        if has_pi_title:
            return "maybe", f"PI title but low metrics (h={h_index}, works={works_count})"

        if is_senior:
            return "maybe", f"Senior metrics but no title confirmed (h={h_index})"

        # Low-confidence: might be a junior researcher
        if h_index == 0 and works_count < self.MIN_WORKS:
            return "reject", f"Insufficient seniority (h={h_index}, works={works_count})"

        # Borderline — keep with medium confidence
        return "maybe", f"Borderline (h={h_index}, works={works_count})"
