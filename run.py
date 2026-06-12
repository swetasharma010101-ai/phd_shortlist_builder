#!/usr/bin/env python3
"""
PhD Shortlist Builder — Main Entry Point
Usage: python run.py --profile sample_profiles/student_001.json [--output sample_output/]
"""

import argparse
import json
import sys
import time
from pathlib import Path

from src.pipeline import ShortlistPipeline
from src.utils.logger import get_logger

logger = get_logger(__name__)


def main():
    parser = argparse.ArgumentParser(
        description="PhD Shortlist Builder — generates ranked supervisor shortlists"
    )
    parser.add_argument(
        "--profile",
        required=True,
        help="Path to student profile JSON",
    )
    parser.add_argument(
        "--output",
        default="sample_output",
        help="Output directory (default: sample_output/)",
    )
    parser.add_argument(
        "--max-results",
        type=int,
        default=100,
        help="Target number of supervisor recommendations (default: 100)",
    )
    parser.add_argument(
        "--ingest-outcomes",
        help="Path to outcomes CSV to ingest before running (optional, bonus feature)",
    )
    args = parser.parse_args()

    # Load student profile
    profile_path = Path(args.profile)
    if not profile_path.exists():
        logger.error(f"Profile not found: {profile_path}")
        sys.exit(1)

    with open(profile_path) as f:
        student_profile = json.load(f)

    logger.info(f"Loaded profile for student: {student_profile.get('student_id', 'unknown')}")

    # Create output dir
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Run pipeline
    start_time = time.time()
    pipeline = ShortlistPipeline(max_results=args.max_results)

    # Optionally ingest outcomes first (bonus feature)
    if args.ingest_outcomes:
        outcomes_path = Path(args.ingest_outcomes)
        if outcomes_path.exists():
            logger.info(f"Ingesting outcomes from: {outcomes_path}")
            pipeline.ingest_outcomes(outcomes_path)
        else:
            logger.warning(f"Outcomes file not found: {outcomes_path}")

    shortlist = pipeline.run(student_profile)

    elapsed = time.time() - start_time
    logger.info(f"Pipeline completed in {elapsed:.1f}s")

    # Save output
    student_id = student_profile.get("student_id", "unknown")
    output_path = output_dir / f"{student_id}.json"
    with open(output_path, "w") as f:
        json.dump(shortlist, f, indent=2, ensure_ascii=False)

    logger.info(f"Shortlist saved to: {output_path}")
    logger.info(f"Total recommendations: {len(shortlist.get('recommendations', []))}")

    # Print summary
    recs = shortlist.get("recommendations", [])
    tiers = {}
    for r in recs:
        t = r.get("tier", "unknown")
        tiers[t] = tiers.get(t, 0) + 1

    print(f"\n{'='*60}")
    print(f"PhD Shortlist Complete — {student_id}")
    print(f"{'='*60}")
    print(f"Total recommendations : {len(recs)}")
    print(f"Wall-clock time       : {elapsed:.1f}s")
    for tier, count in sorted(tiers.items()):
        print(f"  {tier:<20}: {count}")
    print(f"Output                : {output_path}")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()
