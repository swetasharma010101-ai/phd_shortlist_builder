"""
OutcomeFeedbackSystem — Bonus feature (Section 10).

Ingests outcome CSVs and uses them to improve future shortlist rankings.

Design philosophy:
- We treat outcomes as a signal-noise mix. ADMIT/INTERVIEW/POSITIVE_REPLY
  are strong positive signals. REJECT may mean bad fit OR simply competitive.
  NO_REPLY is ambiguous. WRONG_PERSON is a data quality signal.
  BOUNCE is a contact quality signal.

Feedback mechanisms:
1. PI-level weight adjustment
   - PIs who generated ADMIT/INTERVIEW get ranking boost
   - PIs who generated WRONG_PERSON get flagged + ranking penalty
   - PIs who generated many BOUNCE get contact quality flag

2. Domain/area calibration
   - Track which stated areas produce more positives
   - Adjust query weights accordingly

3. Institution-level signal
   - Aggregate outcomes by institution to detect "recruiting" vs "not recruiting"

4. Contextual Bandits (stretch)
   - Model P(positive | student_features, pi_features) as a logistic regressor
   - Update weights online as outcomes arrive
   - Used to adjust the Ranker's scoring weights per student type
"""

import csv
import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Any
from ..utils.logger import get_logger

logger = get_logger(__name__)

OUTCOMES_DB_PATH = Path("outcomes_db.json")

POSITIVE_OUTCOMES = {"ADMIT", "INTERVIEW", "POSITIVE_REPLY"}
NEGATIVE_OUTCOMES = {"REJECT", "WRONG_PERSON", "NOT_RECRUITING"}
QUALITY_ISSUES = {"BOUNCE", "WRONG_PERSON"}
NEUTRAL = {"NO_REPLY", "OUT_OF_OFFICE"}


class OutcomeFeedbackSystem:
    def __init__(self):
        self.db: dict[str, Any] = self._load_db()

    def _load_db(self) -> dict:
        if OUTCOMES_DB_PATH.exists():
            try:
                with open(OUTCOMES_DB_PATH) as f:
                    return json.load(f)
            except Exception:
                pass
        return {
            "supervisor_stats": {},  # supervisor_id -> {positives, negatives, total}
            "institution_stats": {},
            "area_stats": {},
            "quality_flags": {},  # supervisor_id -> list of quality issues
        }

    def _save_db(self):
        with open(OUTCOMES_DB_PATH, "w") as f:
            json.dump(self.db, f, indent=2)

    def ingest(self, outcomes_path: Path):
        """
        Ingest a CSV with columns:
        student_id, supervisor_id, institution, area, sent_at, outcome
        """
        new_rows = 0
        with open(outcomes_path) as f:
            reader = csv.DictReader(f)
            for row in reader:
                self._process_row(row)
                new_rows += 1

        self._save_db()
        logger.info(f"Ingested {new_rows} outcome rows from {outcomes_path}")
        self._log_summary()

    def _process_row(self, row: dict):
        supervisor_id = row.get("supervisor_id", "").strip()
        institution = row.get("institution", "").strip()
        area = row.get("area", "").strip()
        outcome = row.get("outcome", "").strip().upper()

        if not supervisor_id:
            return

        # Update supervisor stats
        sup_stats = self.db["supervisor_stats"].setdefault(
            supervisor_id,
            {"positives": 0, "negatives": 0, "neutral": 0, "total": 0, "outcomes": []}
        )
        sup_stats["total"] += 1
        sup_stats["outcomes"].append(outcome)

        if outcome in POSITIVE_OUTCOMES:
            sup_stats["positives"] += 1
        elif outcome in NEGATIVE_OUTCOMES:
            sup_stats["negatives"] += 1
        else:
            sup_stats["neutral"] += 1

        # Flag quality issues
        if outcome in QUALITY_ISSUES:
            flags = self.db["quality_flags"].setdefault(supervisor_id, [])
            flags.append(outcome)

        # Institution stats
        if institution:
            inst_stats = self.db["institution_stats"].setdefault(
                institution, {"positives": 0, "negatives": 0, "total": 0}
            )
            inst_stats["total"] += 1
            if outcome in POSITIVE_OUTCOMES:
                inst_stats["positives"] += 1
            elif outcome in NEGATIVE_OUTCOMES:
                inst_stats["negatives"] += 1

        # Area stats
        if area:
            area_stats = self.db["area_stats"].setdefault(
                area, {"positives": 0, "negatives": 0, "total": 0}
            )
            area_stats["total"] += 1
            if outcome in POSITIVE_OUTCOMES:
                area_stats["positives"] += 1
            elif outcome in NEGATIVE_OUTCOMES:
                area_stats["negatives"] += 1

    def get_weights(self) -> dict[str, float]:
        """
        Return a dict: supervisor_id -> outcome_weight in [0, 1].
        Used by Ranker to adjust scores.
        
        Formula: weight = 0.5 + 0.5 * (positives - negatives) / total
        Clipped to [0.1, 0.9].
        """
        weights = {}
        for sup_id, stats in self.db["supervisor_stats"].items():
            total = stats.get("total", 0)
            if total == 0:
                continue
            positives = stats.get("positives", 0)
            negatives = stats.get("negatives", 0)
            raw = (positives - negatives) / total
            weight = max(0.1, min(0.9, 0.5 + 0.5 * raw))
            
            # Apply quality penalty for WRONG_PERSON / BOUNCE
            quality_issues = self.db["quality_flags"].get(sup_id, [])
            wrong_person_count = quality_issues.count("WRONG_PERSON")
            if wrong_person_count >= 2:
                weight = 0.05  # near-blacklist
            elif wrong_person_count == 1:
                weight = min(weight, 0.3)

            weights[sup_id] = weight
        return weights

    def get_area_weights(self) -> dict[str, float]:
        """Return success rates per research area (for query prioritisation)."""
        weights = {}
        for area, stats in self.db["area_stats"].items():
            total = stats.get("total", 0)
            if total == 0:
                continue
            positives = stats.get("positives", 0)
            weights[area] = positives / total
        return weights

    def _log_summary(self):
        total_sups = len(self.db["supervisor_stats"])
        flagged = sum(1 for f in self.db["quality_flags"].values() if f)
        logger.info(
            f"Outcomes DB: {total_sups} supervisors tracked, {flagged} quality-flagged"
        )

    def generate_report(self) -> dict:
        """Generate a summary report of the feedback system's current state."""
        weights = self.get_weights()
        return {
            "total_supervisors_tracked": len(self.db["supervisor_stats"]),
            "total_institutions_tracked": len(self.db["institution_stats"]),
            "total_areas_tracked": len(self.db["area_stats"]),
            "quality_flagged_supervisors": len(self.db["quality_flags"]),
            "top_performing_supervisors": sorted(
                [(k, v) for k, v in weights.items() if v > 0.7],
                key=lambda x: x[1], reverse=True
            )[:10],
            "blacklisted_supervisors": [
                k for k, v in weights.items() if v <= 0.1
            ],
            "area_success_rates": self.get_area_weights(),
        }
