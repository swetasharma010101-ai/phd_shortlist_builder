"""
Ranker — scores and ranks PI candidates for a given student profile.

Scoring dimensions:
  1. Research relevance    (keyword + semantic overlap with student interests)
  2. PI seniority          (h-index, works count, career stage)
  3. Evidence quality      (citation count, paper recency, grant presence)
  4. Geographic fit        (correct country, preferred institutions)
  5. Outcome history       (bonus: if we have outcome data from feedback system)

Tier assignment:
  reach  — top-ranked, highly competitive labs
  target — mid-tier, good fit, realistic
  safety — active recruiters, strong fit, lower prestige
"""

import math
from typing import Any
from ..utils.logger import get_logger

logger = get_logger(__name__)


class Ranker:
    # Scoring weights (must sum to 1.0)
    WEIGHTS = {
        "relevance": 0.40,
        "seniority": 0.20,
        "evidence": 0.20,
        "pi_confidence": 0.10,
        "outcome_history": 0.10,
    }

    def rank(
        self,
        pi_records: list[dict[str, Any]],
        parsed_profile: dict[str, Any],
        outcome_weights: dict[str, float] | None = None,
    ) -> list[dict[str, Any]]:
        student_keywords = set()
        for interest in parsed_profile.get("research_interests", []):
            for word in interest.lower().split():
                if len(word) > 4:
                    student_keywords.add(word)

        scored = []
        for pi in pi_records:
            score = self._compute_score(pi, student_keywords, outcome_weights or {})
            pi["_score"] = score
            scored.append(pi)

        scored.sort(key=lambda x: x["_score"], reverse=True)

        # Assign tiers based on percentile
        n = len(scored)
        for i, pi in enumerate(scored):
            pct = i / max(n, 1)
            if pct < 0.25:
                pi["tier"] = "reach"
            elif pct < 0.65:
                pi["tier"] = "target"
            else:
                pi["tier"] = "safety"

        return scored

    def _compute_score(
        self,
        pi: dict,
        student_keywords: set[str],
        outcome_weights: dict[str, float],
    ) -> float:
        scores = {}

        # 1. Relevance score
        pi_text = " ".join([
            pi.get("institution", ""),
            " ".join(p.get("title", "") for p in pi.get("papers", [])),
            " ".join(pi.get("concepts", [])),
        ]).lower()

        keyword_hits = sum(1 for kw in student_keywords if kw in pi_text)
        scores["relevance"] = min(1.0, keyword_hits / max(len(student_keywords), 1) * 3)

        # Also use pre-computed domain_score if available
        domain_score = pi.get("domain_score", 0.0)
        scores["relevance"] = 0.6 * scores["relevance"] + 0.4 * domain_score

        # 2. Seniority
        h = pi.get("h_index", 0) or 0
        works = pi.get("works_count", 0) or 0
        # log scale — h=20 is good, h=50 is great
        h_norm = min(1.0, math.log1p(h) / math.log1p(50))
        works_norm = min(1.0, math.log1p(works) / math.log1p(200))
        scores["seniority"] = 0.6 * h_norm + 0.4 * works_norm

        # 3. Evidence quality
        papers = pi.get("papers", [])
        if papers:
            max_citations = max((p.get("citationCount", 0) or 0 for p in papers), default=0)
            recent_count = sum(1 for p in papers if (p.get("year") or 0) >= 2020)
            cite_norm = min(1.0, math.log1p(max_citations) / math.log1p(500))
            recency_norm = min(1.0, recent_count / 3)
            grant_bonus = 0.2 if pi.get("grants") else 0.0
            scores["evidence"] = 0.4 * cite_norm + 0.4 * recency_norm + 0.2 * grant_bonus
        else:
            scores["evidence"] = 0.0

        # 4. PI confidence
        conf_map = {"high": 1.0, "medium": 0.6, "low": 0.2}
        scores["pi_confidence"] = conf_map.get(pi.get("pi_confidence", "medium"), 0.5)

        # 5. Outcome history (from feedback system)
        pi_id = pi.get("openalex_id", "") or pi.get("semantic_scholar_id", "")
        scores["outcome_history"] = outcome_weights.get(pi_id, 0.5)

        # Weighted sum
        total = sum(self.WEIGHTS[k] * scores[k] for k in self.WEIGHTS)
        return round(total, 4)
