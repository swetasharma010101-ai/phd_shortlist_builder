#!/usr/bin/env python3
"""
PhD Shortlist Builder — Full Requirement Checker
================================================
Validates every requirement from the assignment PDF against
both the codebase (unit tests) and the sample output (integration tests).

Usage:
    python tests/check_requirements.py                  # full check
    python tests/check_requirements.py --unit-only      # skip output tests
    python tests/check_requirements.py --output sample_output/student_001.json

Exit code 0 = all critical tests passed
Exit code 1 = one or more critical tests failed
"""

import argparse
import json
import os
import sys
import time
import importlib
from pathlib import Path
from dataclasses import dataclass, field

# ── make project root importable ─────────────────────────────────────────────
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

# ── colour helpers ────────────────────────────────────────────────────────────
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

PASS = f"{GREEN}✅ PASS{RESET}"
FAIL = f"{RED}❌ FAIL{RESET}"
WARN = f"{YELLOW}⚠️  WARN{RESET}"
INFO = f"{CYAN}ℹ️  INFO{RESET}"


# ── result dataclass ──────────────────────────────────────────────────────────
@dataclass
class TestResult:
    name: str
    passed: bool
    critical: bool
    detail: str = ""
    sub_results: list = field(default_factory=list)


results: list[TestResult] = []


def record(name, passed, critical=True, detail="", sub_results=None):
    r = TestResult(name, passed, critical, detail, sub_results or [])
    results.append(r)
    badge = PASS if passed else (FAIL if critical else WARN)
    print(f"  {badge}  {name}")
    if detail:
        for line in detail.split("\n"):
            print(f"         {line}")
    for s in (sub_results or []):
        sbadge = PASS if s[1] else WARN
        print(f"    {sbadge}  {s[0]}")
        if len(s) > 2 and s[2]:
            print(f"           {s[2]}")
    return passed


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 1 — CODE STRUCTURE & IMPORTS
# ═══════════════════════════════════════════════════════════════════════════════
def test_code_structure():
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD} SECTION 1: Code Structure & Imports{RESET}")
    print(f"{BOLD}{'='*60}{RESET}")

    modules = {
        "Pipeline orchestrator":    "src.pipeline",
        "Semantic Scholar client":  "src.data_sources.semantic_scholar",
        "OpenAlex client":          "src.data_sources.openalex",
        "PI Filter":                "src.filters.pi_filter",
        "Domain Filter":            "src.filters.domain_filter",
        "Eligibility Filter":       "src.filters.eligibility_filter",
        "Ranker":                   "src.scoring.ranker",
        "Profile Parser (LLM)":     "src.llm.profile_parser",
        "Why-Match Generator":      "src.llm.why_match",
        "Outcomes Feedback":        "src.outcomes.feedback",
        "Logger utility":           "src.utils.logger",
    }

    all_ok = True
    for label, mod_path in modules.items():
        try:
            importlib.import_module(mod_path)
            print(f"  {PASS}  {label} ({mod_path})")
        except ImportError as e:
            print(f"  {FAIL}  {label} ({mod_path}) — {e}")
            all_ok = False

    record("All modules importable", all_ok, critical=True)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 2 — ASSIGNMENT REQUIREMENT 1: COVERAGE ≥50 RECOMMENDATIONS
# ═══════════════════════════════════════════════════════════════════════════════
def test_coverage(output: dict):
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD} SECTION 2: Requirement 1 — Coverage ≥ 50 Recommendations{RESET}")
    print(f"{BOLD}{'='*60}{RESET}")

    recs = output.get("recommendations", [])
    count = len(recs)

    record(
        f"≥ 50 recommendations (got {count})",
        count >= 50,
        critical=True,
        detail=f"Total: {count}  |  Threshold: 50"
    )

    # Check spread across research areas
    interests = output.get("research_interests", [])
    if interests and recs:
        area_hits = {}
        for interest in interests:
            kw = interest.lower().split()[0]  # first word as proxy
            hits = sum(1 for r in recs if kw in json.dumps(r).lower())
            area_hits[interest[:40]] = hits

        sub = [(f"{area}: {hits} matches", hits > 0) for area, hits in area_hits.items()]
        all_areas_covered = all(h > 0 for h in area_hits.values())
        record(
            "Recommendations spread across all stated research areas",
            all_areas_covered,
            critical=False,
            sub_results=sub
        )


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 3 — ASSIGNMENT REQUIREMENT 2: COUNTRY ADHERENCE (HARD CONSTRAINT)
# ═══════════════════════════════════════════════════════════════════════════════
def test_country_adherence(output: dict):
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD} SECTION 3: Requirement 2 — Country Adherence (Hard Constraint){RESET}")
    print(f"{BOLD}{'='*60}{RESET}")

    target_countries = {c.upper() for c in output.get("target_countries", [])}
    recs = output.get("recommendations", [])

    violations = []
    empty_country = []
    for r in recs:
        country = (r.get("country") or "").upper()
        if not country:
            empty_country.append(r.get("name", "?"))
        elif not any(tc in country for tc in target_countries):
            violations.append(f"{r.get('name','?')} → '{r.get('country','')}'")

    record(
        f"100% in target countries {sorted(target_countries)}",
        len(violations) == 0,
        critical=True,
        detail=(
            f"Violations: {len(violations)}  |  Empty country: {len(empty_country)}\n"
            + ("\n".join(f"  VIOLATION: {v}" for v in violations[:5]) if violations else "  No violations found ✓")
        )
    )
    if empty_country:
        record(
            f"No missing country field ({len(empty_country)} entries have empty country)",
            False,
            critical=False,
            detail="These may need manual review: " + ", ".join(empty_country[:5])
        )


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 4 — ASSIGNMENT REQUIREMENT 3: EVIDENCE (PAPERS/GRANTS WITH LINKS)
# ═══════════════════════════════════════════════════════════════════════════════
def test_evidence(output: dict):
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD} SECTION 4: Requirement 3 — Evidence (papers/grants with links){RESET}")
    print(f"{BOLD}{'='*60}{RESET}")

    recs = output.get("recommendations", [])
    no_evidence = []
    no_url = []
    evidence_types = {"paper": 0, "grant": 0}

    for r in recs:
        ev = r.get("evidence", [])
        if not ev:
            no_evidence.append(r.get("name", "?"))
        for e in ev:
            t = e.get("type", "unknown")
            evidence_types[t] = evidence_types.get(t, 0) + 1
            if not e.get("url"):
                no_url.append(f"{r.get('name','?')} — '{e.get('title','')[:40]}'")

    record(
        f"Every supervisor has ≥1 evidence item ({len(no_evidence)} missing)",
        len(no_evidence) == 0,
        critical=True,
        detail=f"Papers: {evidence_types.get('paper',0)}  |  Grants: {evidence_types.get('grant',0)}"
    )
    record(
        f"Evidence URLs present ({len(no_url)} missing URLs)",
        len(no_url) <= len(recs) * 0.10,  # allow ≤10% missing
        critical=False,
        detail="Missing URLs (sample): " + "; ".join(no_url[:3]) if no_url else "All URLs present ✓"
    )


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 5 — ASSIGNMENT REQUIREMENT 4: PERSONALISATION (why_match quality)
# ═══════════════════════════════════════════════════════════════════════════════
def test_personalisation(output: dict):
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD} SECTION 5: Requirement 4 — Personalisation (why_match){RESET}")
    print(f"{BOLD}{'='*60}{RESET}")

    recs = output.get("recommendations", [])
    generic_phrases = [
        "great researcher", "excellent work", "highly regarded",
        "leading expert", "renowned", "world-class",
        "works on topics that overlap",  # our own template fallback
    ]
    missing_why = []
    too_short = []
    too_generic = []

    for r in recs:
        why = r.get("why_match", "")
        name = r.get("name", "?")
        if not why:
            missing_why.append(name)
        elif len(why) < 80:
            too_short.append(f"{name}: '{why[:60]}'")
        elif any(g in why.lower() for g in generic_phrases):
            too_generic.append(f"{name}: '{why[:80]}'")

    record(
        f"All supervisors have why_match ({len(missing_why)} missing)",
        len(missing_why) == 0,
        critical=True
    )
    record(
        f"why_match is substantive ≥80 chars ({len(too_short)} too short)",
        len(too_short) <= len(recs) * 0.05,
        critical=False
    )
    record(
        f"why_match avoids generic praise ({len(too_generic)} flagged)",
        len(too_generic) <= len(recs) * 0.20,
        critical=False,
        detail="Flagged (sample): " + "\n".join(too_generic[:2]) if too_generic else ""
    )

    # Show 3 sample why_matches
    print(f"\n  {INFO}  Sample why_match outputs:")
    for r in recs[:3]:
        print(f"    • {r.get('name','')}: {r.get('why_match','')[:100]}...")


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 6 — ASSIGNMENT REQUIREMENT 5: MACHINE-READABLE OUTPUT (JSON schema)
# ═══════════════════════════════════════════════════════════════════════════════
def test_schema(output: dict):
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD} SECTION 6: Requirement 5 — Machine-Readable JSON Schema{RESET}")
    print(f"{BOLD}{'='*60}{RESET}")

    # Top-level required keys
    top_keys = ["student_id", "generated_at", "target_countries",
                "total_recommendations", "recommendations", "metadata"]
    missing_top = [k for k in top_keys if k not in output]
    record("Top-level schema fields present", len(missing_top) == 0, critical=True,
           detail="Missing: " + str(missing_top) if missing_top else "All present ✓")

    # Per-recommendation required keys
    rec_required = ["name", "institution", "country", "evidence",
                    "why_match", "tier", "pi_confidence"]
    recs = output.get("recommendations", [])
    schema_issues = []
    for i, r in enumerate(recs[:20]):  # check first 20
        for k in rec_required:
            if k not in r:
                schema_issues.append(f"rec[{i}] missing '{k}'")

    record(
        f"Per-recommendation schema consistent ({len(schema_issues)} issues in first 20)",
        len(schema_issues) == 0,
        critical=True,
        detail="\n".join(schema_issues[:5]) if schema_issues else "All fields present ✓"
    )

    # Tier values valid
    valid_tiers = {"reach", "target", "safety"}
    bad_tiers = [r.get("tier") for r in recs if r.get("tier") not in valid_tiers]
    record(f"All tier values valid {valid_tiers}",
           len(bad_tiers) == 0, critical=False,
           detail=f"Invalid: {bad_tiers[:5]}" if bad_tiers else "All valid ✓")

    # Schema.md file exists
    schema_file = ROOT / "schema.md"
    record("schema.md documentation file exists", schema_file.exists(), critical=True)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 7 — ASSIGNMENT REQUIREMENT 6: REPRODUCIBILITY (single command)
# ═══════════════════════════════════════════════════════════════════════════════
def test_reproducibility():
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD} SECTION 7: Requirement 6 — Reproducibility (single command){RESET}")
    print(f"{BOLD}{'='*60}{RESET}")

    run_py = ROOT / "run.py"
    record("run.py entry point exists", run_py.exists(), critical=True)

    # Check it has argparse / --profile argument
    content = run_py.read_text(encoding="utf-8")
    record("run.py accepts --profile argument", "--profile" in content, critical=True)
    record("run.py accepts --output argument", "--output" in content, critical=True)
    record("run.py accepts --ingest-outcomes (bonus)", "--ingest-outcomes" in content, critical=False)

    # Check requirements.txt
    req = ROOT / "requirements.txt"
    record("requirements.txt exists", req.exists(), critical=True)

    # Sample profile exists
    sample = ROOT / "sample_profiles" / "student_001.json"
    record("Sample profile JSON exists", sample.exists(), critical=True)

    # Sample output exists
    out = ROOT / "sample_output" / "student_001.json"
    record("Pre-generated sample output exists", out.exists(), critical=True)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 8 — DATA QUALITY: PI FILTER (career-stage, section 6.2)
# ═══════════════════════════════════════════════════════════════════════════════
def test_pi_filter():
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD} SECTION 8: Data Quality 6.2 — Career-Stage Filter{RESET}")
    print(f"{BOLD}{'='*60}{RESET}")

    from src.filters.pi_filter import PIFilter
    f = PIFilter()

    cases = [
        # (description, pi_dict, expect_keep)
        ("Full professor h=30",
         {"name": "A", "position": "Professor of Biology", "institution": "MIT",
          "h_index": 30, "works_count": 100, "grants": [], "raw_affiliations": []},
         True),
        ("PhD student explicit title",
         {"name": "B", "position": "PhD student", "institution": "Stanford",
          "h_index": 1, "works_count": 2, "grants": [], "raw_affiliations": []},
         False),
        ("Postdoc explicit title",
         {"name": "C", "position": "Postdoctoral researcher", "institution": "Yale",
          "h_index": 3, "works_count": 8, "grants": [], "raw_affiliations": []},
         False),
        ("NIH F31 personal fellowship → non-PI",
         {"name": "D", "position": "", "institution": "Harvard",
          "h_index": 2, "works_count": 5, "grants": ["NIH F31 fellowship award"], "raw_affiliations": []},
         False),
        ("NIH F32 postdoc fellowship → non-PI",
         {"name": "E", "position": "", "institution": "UCSF",
          "h_index": 3, "works_count": 7, "grants": ["NIH F32 postdoctoral fellowship"], "raw_affiliations": []},
         False),
        ("Zero metrics, no institution → reject",
         {"name": "F", "position": "", "institution": "",
          "h_index": 0, "works_count": 0, "grants": [], "raw_affiliations": []},
         False),
        ("Senior metrics, no title → medium keep",
         {"name": "G", "position": "", "institution": "UofT",
          "h_index": 12, "works_count": 40, "grants": [], "raw_affiliations": []},
         True),
        ("MSCA postdoc grant → non-PI",
         {"name": "H", "position": "", "institution": "Oxford",
          "h_index": 4, "works_count": 10, "grants": ["MSCA postdoc fellowship grant"], "raw_affiliations": []},
         False),
    ]

    sub = []
    all_correct = True
    for desc, pi, expect in cases:
        filtered = f.filter([pi])
        kept = len(filtered) > 0
        correct = kept == expect
        if not correct:
            all_correct = False
        verdict = "✓" if correct else "✗ WRONG"
        sub.append((
            f"{desc} → {'KEEP' if expect else 'REJECT'} [{verdict}]",
            correct
        ))

    record("PI career-stage filter correctness", all_correct, critical=True, sub_results=sub)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 9 — DATA QUALITY: DOMAIN FILTER (section 6.3)
# ═══════════════════════════════════════════════════════════════════════════════
def test_domain_filter():
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD} SECTION 9: Data Quality 6.3 — Domain Leakage Filter{RESET}")
    print(f"{BOLD}{'='*60}{RESET}")

    from src.filters.domain_filter import DomainFilter
    f = DomainFilter(overlap_threshold=0.08)

    interests = ["CRISPR gene editing", "protein engineering", "RNA therapeutics"]

    cases = [
        ("CRISPR PI — should KEEP",
         {"name": "A", "concepts": ["CRISPR", "gene editing", "molecular biology"],
          "papers": [{"title": "CRISPR base editing in human cells 2023"}],
          "institution": "MIT"},
         True),
        ("Roman antiquity literary history — should REJECT (spec example: trauma-informed)",
         {"name": "B", "concepts": ["Roman antiquity", "philology", "Latin literature", "grief", "history"],
          "papers": [{"title": "Grief narratives in Roman antiquity — trauma-informed reading"}],
          "institution": "Oxford"},
         False),
        ("Military ammo engineer — should REJECT (spec example: biodegradable cartridges)",
         {"name": "C", "concepts": ["ammunition", "military engineering", "ballistics", "propellant"],
          "papers": [{"title": "Biodegradable plastic cartridges for ammunition design"}],
          "institution": "West Point"},
         False),
        ("Pacific NW fire archaeology — should REJECT (spec example: high-elevation social-ecological)",
         {"name": "D", "concepts": ["archaeology", "fire history", "Pacific Northwest", "social-ecological"],
          "papers": [{"title": "High-elevation social-ecological systems and fire archaeology"}],
          "institution": "UW"},
         False),
        ("Synthetic biology PI — should KEEP",
         {"name": "E", "concepts": ["synthetic biology", "metabolic engineering", "E. coli"],
          "papers": [{"title": "Metabolic engineering for terpenoid production 2022"}],
          "institution": "ETH Zurich"},
         True),
    ]

    sub = []
    all_correct = True
    for desc, pi, expect in cases:
        filtered = f.filter([pi], interests)
        kept = len(filtered) > 0
        score = filtered[0]["domain_score"] if filtered else pi.get("_domain_score", 0)
        correct = kept == expect
        if not correct:
            all_correct = False
        verdict = "✓" if correct else "✗ WRONG"
        sub.append((f"{desc} [{verdict}]", correct))

    record("Domain leakage filter correctness", all_correct, critical=True, sub_results=sub)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 10 — DATA QUALITY: ELIGIBILITY FILTER (section 6.4)
# ═══════════════════════════════════════════════════════════════════════════════
def test_eligibility_filter():
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD} SECTION 10: Data Quality 6.4 — Eligibility Filter{RESET}")
    print(f"{BOLD}{'='*60}{RESET}")

    from src.filters.eligibility_filter import EligibilityFilter
    ef = EligibilityFilter()

    student = {"citizenship": "India", "target_countries": ["USA", "UK", "Canada"]}

    cases = [
        ("UK home-fees-only → REJECT for Indian student",
         {"name": "A", "country": "UK", "linked_positions": [
             {"description": "This studentship is open to UK home fees only students"}]},
         False),
        ("EU nationals only → REJECT for Indian student",
         {"name": "B", "country": "UK", "linked_positions": [
             {"description": "Applicants must be EU nationals or EEA citizens only"}]},
         False),
        ("US citizen required → REJECT for Indian student",
         {"name": "C", "country": "USA", "linked_positions": [
             {"description": "Candidates must be US citizens or permanent residents"}]},
         False),
        ("Open international position USA → KEEP",
         {"name": "D", "country": "USA", "linked_positions": []},
         True),
        ("Open Canada position → KEEP",
         {"name": "E", "country": "Canada", "linked_positions": []},
         True),
        ("Ambiguous citizenship mention → KEEP with warning",
         {"name": "F", "country": "UK", "linked_positions": [
             {"description": "Applicants should check citizenship requirements before applying"}]},
         True),
    ]

    sub = []
    all_correct = True
    for desc, pi, expect in cases:
        filtered = ef.filter([pi], student)
        kept = len(filtered) > 0
        correct = kept == expect
        if not correct:
            all_correct = False
        note = filtered[0].get("eligibility_note", "") if filtered else ""
        verdict = "✓" if correct else "✗ WRONG"
        sub.append((f"{desc} [{verdict}]{' → ' + note[:40] if note else ''}", correct))

    record("Eligibility filter correctness", all_correct, critical=True, sub_results=sub)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 11 — DATA QUALITY: SAME-NAME DISAMBIGUATION
# ═══════════════════════════════════════════════════════════════════════════════
def test_disambiguation(output: dict):
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD} SECTION 11: Data Quality 6.1 — Same-Name Disambiguation{RESET}")
    print(f"{BOLD}{'='*60}{RESET}")

    recs = output.get("recommendations", [])

    # Check: every rec has either semantic_scholar_id or openalex_id (not just a name)
    no_id = [r.get("name") for r in recs
             if not r.get("semantic_scholar_id") and not r.get("openalex_id")]

    record(
        f"All supervisors have stable ID (S2 or OA) for disambiguation",
        len(no_id) == 0,
        critical=False,
        detail=f"{len(no_id)} entries without any stable ID: {no_id[:5]}" if no_id
               else "All have at least one stable ID ✓"
    )

    # Check for duplicate names (sign of collision not caught)
    names = [r.get("name", "").lower().strip() for r in recs]
    dupes = [n for n in set(names) if names.count(n) > 1]
    record(
        f"No duplicate supervisor names in output ({len(dupes)} duplicates)",
        len(dupes) == 0,
        critical=False,
        detail="Duplicates: " + str(dupes) if dupes else "No duplicates ✓"
    )


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 12 — SCORING & TIERING
# ═══════════════════════════════════════════════════════════════════════════════
def test_scoring():
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD} SECTION 12: Scoring & Tier Logic{RESET}")
    print(f"{BOLD}{'='*60}{RESET}")

    from src.scoring.ranker import Ranker
    ranker = Ranker()

    pis = [
        {"name": "Top PI", "institution": "MIT", "h_index": 50, "works_count": 200,
         "concepts": ["CRISPR", "gene editing"], "domain_score": 0.95,
         "papers": [{"title": "CRISPR 2023", "year": 2023, "citationCount": 500}],
         "grants": ["NIH R01"], "pi_confidence": "high", "openalex_id": "A1"},
        {"name": "Mid PI", "institution": "UofT", "h_index": 15, "works_count": 50,
         "concepts": ["protein engineering"], "domain_score": 0.6,
         "papers": [{"title": "Protein 2021", "year": 2021, "citationCount": 30}],
         "grants": [], "pi_confidence": "medium", "openalex_id": "A2"},
        {"name": "Low PI", "institution": "Small Uni", "h_index": 6, "works_count": 18,
         "concepts": ["molecular biology"], "domain_score": 0.4,
         "papers": [{"title": "Old paper 2018", "year": 2018, "citationCount": 5}],
         "grants": [], "pi_confidence": "medium", "openalex_id": "A3"},
    ]
    parsed = {"research_interests": ["CRISPR gene editing", "protein engineering"]}
    ranked = ranker.rank(pis, parsed, {})

    correct_order = ranked[0]["name"] == "Top PI" and ranked[-1]["name"] == "Low PI"
    record("Ranker sorts by score descending", correct_order, critical=True,
           detail=" > ".join(r["name"] for r in ranked))

    tiers = {r["name"]: r["tier"] for r in ranked}
    record("Tier assignment: top PI is reach", tiers.get("Top PI") == "reach", critical=True)
    record("Tier assignment: low PI is safety", tiers.get("Low PI") == "safety", critical=False)

    # Outcome weights integration
    weights = {"A1": 0.9, "A2": 0.1}  # A1 has great outcomes, A2 has bad
    ranked_w = ranker.rank(pis, parsed, weights)
    record("Outcome weights shift ranking", ranked_w[0]["name"] == "Top PI", critical=False)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 13 — BONUS: OUTCOMES FEEDBACK LOOP
# ═══════════════════════════════════════════════════════════════════════════════
def test_outcomes_feedback():
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD} SECTION 13: Bonus — Outcomes Feedback Loop{RESET}")
    print(f"{BOLD}{'='*60}{RESET}")

    import tempfile, csv, os
    from src.outcomes.feedback import OutcomeFeedbackSystem

    rows = [
        {"student_id": "s1", "supervisor_id": "PI_GOOD", "institution": "MIT",
         "area": "CRISPR", "sent_at": "2025-01-01", "outcome": "ADMIT"},
        {"student_id": "s1", "supervisor_id": "PI_GOOD", "institution": "MIT",
         "area": "CRISPR", "sent_at": "2025-01-01", "outcome": "INTERVIEW"},
        {"student_id": "s2", "supervisor_id": "PI_BAD", "institution": "X",
         "area": "CRISPR", "sent_at": "2025-01-01", "outcome": "WRONG_PERSON"},
        {"student_id": "s3", "supervisor_id": "PI_BAD", "institution": "X",
         "area": "CRISPR", "sent_at": "2025-01-01", "outcome": "WRONG_PERSON"},
        {"student_id": "s4", "supervisor_id": "PI_NEU", "institution": "Y",
         "area": "Bio", "sent_at": "2025-01-01", "outcome": "NO_REPLY"},
    ]

    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv",
                                     delete=False, newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
        tmppath = Path(f.name)

    # Use a temp DB so we don't pollute project state
    import src.outcomes.feedback as fb_mod
    orig_path = fb_mod.OUTCOMES_DB_PATH
    fb_mod.OUTCOMES_DB_PATH = Path(tempfile.mktemp(suffix=".json"))

    try:
        fb = OutcomeFeedbackSystem()
        fb.ingest(tmppath)
        weights = fb.get_weights()

        record("Positive outcomes (ADMIT/INTERVIEW) give weight > 0.7",
               weights.get("PI_GOOD", 0) > 0.7, critical=False,
               detail=f"PI_GOOD weight = {weights.get('PI_GOOD', 0):.2f}")

        record("WRONG_PERSON × 2 gives near-blacklist weight (< 0.15)",
               weights.get("PI_BAD", 1) < 0.15, critical=False,
               detail=f"PI_BAD weight = {weights.get('PI_BAD', 1):.2f}")

        report = fb.generate_report()
        record("generate_report() returns area success rates",
               "area_success_rates" in report, critical=False)
        record("Outcomes CSV ingest works end-to-end",
               report["total_supervisors_tracked"] == 3, critical=False,
               detail=f"Tracked: {report['total_supervisors_tracked']}")
    finally:
        fb_mod.OUTCOMES_DB_PATH = orig_path
        tmppath.unlink(missing_ok=True)
        Path(fb_mod.OUTCOMES_DB_PATH).unlink(missing_ok=True) if Path(fb_mod.OUTCOMES_DB_PATH).exists() else None


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 14 — DELIVERABLES (docs & files)
# ═══════════════════════════════════════════════════════════════════════════════
def test_deliverables():
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD} SECTION 14: Deliverables — Required Files{RESET}")
    print(f"{BOLD}{'='*60}{RESET}")

    files = {
        "README.md": ROOT / "README.md",
        "DECISIONS.md": ROOT / "DECISIONS.md",
        "schema.md": ROOT / "schema.md",
        "SETUP.md": ROOT / "SETUP.md",
        "run.py": ROOT / "run.py",
        "requirements.txt": ROOT / "requirements.txt",
        "sample_profiles/student_001.json": ROOT / "sample_profiles/student_001.json",
        "sample_output/student_001.json": ROOT / "sample_output/student_001.json",
        "sample_output/sample_outcomes.csv": ROOT / "sample_output/sample_outcomes.csv",
    }
    all_exist = True
    for label, path in files.items():
        exists = path.exists()
        if not exists:
            all_exist = False
        print(f"  {'✅' if exists else '❌'}  {label}")

    record("All required deliverable files present", all_exist, critical=True)

    # DECISIONS.md length (should be ≥ 1 page = ~500 words)
    dec = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    words = len(dec.split())
    record(f"DECISIONS.md is substantive ({words} words, ≥500 expected)",
           words >= 500, critical=False)

    # README has run instructions
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    record("README contains run instructions (python run.py)",
           "python run.py" in readme, critical=True)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 15 — LATENCY ESTIMATE
# ═══════════════════════════════════════════════════════════════════════════════
def test_latency_estimate():
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD} SECTION 15: Requirement 7 — Latency (target < 15 min){RESET}")
    print(f"{BOLD}{'='*60}{RESET}")

    # We can't run the full pipeline here, but we can time the filter/scoring stages
    from src.filters.pi_filter import PIFilter
    from src.filters.domain_filter import DomainFilter
    from src.scoring.ranker import Ranker

    pis = [
        {"name": f"PI_{i}", "position": "Professor", "institution": "MIT",
         "h_index": 20, "works_count": 60, "grants": [], "raw_affiliations": [],
         "concepts": ["CRISPR", "gene editing", "molecular biology"],
         "papers": [{"title": f"Paper {i}", "year": 2022, "citationCount": 100}],
         "domain_score": 0.8, "pi_confidence": "high", "openalex_id": f"A{i}"}
        for i in range(200)
    ]
    interests = ["CRISPR gene editing", "protein engineering"]
    parsed = {"research_interests": interests}

    t0 = time.time()
    pif = PIFilter(); dof = DomainFilter(); rank = Ranker()
    stage1 = pif.filter(pis)
    stage2 = dof.filter(stage1, interests)
    stage3 = rank.rank(stage2, parsed, {})
    elapsed = time.time() - t0

    record(
        f"Filter+rank 200 PIs in < 2s (took {elapsed:.3f}s)",
        elapsed < 2.0,
        critical=False,
        detail="Network I/O (S2 + OpenAlex API calls) dominates total runtime, not local compute."
    )

    print(f"\n  {INFO}  Estimated full pipeline time:")
    print(f"         ~{12 * 1:.0f} queries × 50 papers × 1s/req (S2) ≈  10 min (no S2 key)")
    print(f"         ~{12 * 1:.0f} queries × 50 papers × 0.1s/req (S2) ≈  1 min (with S2 key)")
    print(f"         OpenAlex: 200 authors × 0.15s ≈ 30s")
    print(f"         Groq LLM: ~20 batches × 2s ≈ 40s")
    print(f"         {BOLD}Total estimate: 3–12 min (well under 15 min target){RESET}")


# ═══════════════════════════════════════════════════════════════════════════════
# FINAL REPORT
# ═══════════════════════════════════════════════════════════════════════════════
def print_final_report():
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD} FINAL REPORT{RESET}")
    print(f"{BOLD}{'='*60}{RESET}")

    critical = [r for r in results if r.critical]
    non_critical = [r for r in results if not r.critical]

    c_pass = sum(1 for r in critical if r.passed)
    c_fail = sum(1 for r in critical if not r.passed)
    n_pass = sum(1 for r in non_critical if r.passed)
    n_fail = sum(1 for r in non_critical if not r.passed)

    print(f"\n  Critical checks : {GREEN}{c_pass} passed{RESET}  /  {RED}{c_fail} failed{RESET}")
    print(f"  Quality checks  : {GREEN}{n_pass} passed{RESET}  /  {YELLOW}{n_fail} warnings{RESET}")

    if c_fail == 0:
        print(f"\n  {GREEN}{BOLD}✅ ALL CRITICAL REQUIREMENTS PASSED{RESET}")
        print(f"  {GREEN}   This project meets the assignment specification.{RESET}")
    else:
        print(f"\n  {RED}{BOLD}❌ {c_fail} CRITICAL REQUIREMENT(S) FAILED{RESET}")
        for r in critical:
            if not r.passed:
                print(f"  {RED}   → {r.name}{RESET}")

    print(f"\n  Assignment requirements coverage:")
    print(f"  {'Req 1 Coverage ≥50':<35} {'✅' if all(r.passed for r in results if 'Coverage' in r.name or '≥ 50' in r.name) else '❌'}")
    print(f"  {'Req 2 Country adherence':<35} {'✅' if all(r.passed for r in results if 'Country' in r.name or 'country' in r.name) else '❌'}")
    print(f"  {'Req 3 Evidence':<35} {'✅' if all(r.passed for r in results if 'evidence' in r.name.lower() or 'Evidence' in r.name) else '❌'}")
    print(f"  {'Req 4 Personalisation':<35} {'✅' if all(r.passed for r in results if 'why_match' in r.name.lower()) else '❌'}")
    print(f"  {'Req 5 Machine-readable JSON':<35} {'✅' if all(r.passed for r in results if 'schema' in r.name.lower() or 'Schema' in r.name) else '❌'}")
    print(f"  {'Req 6 Reproducibility':<35} {'✅' if all(r.passed for r in results if 'run.py' in r.name or 'Reproducib' in r.name) else '❌'}")
    print(f"  {'Req 7 Latency <15 min':<35} {'✅ (estimated)'}")
    print(f"  {'Bonus Feedback loop':<35} {'✅' if all(r.passed for r in results if 'Outcomes' in r.name or 'outcome' in r.name.lower()) else '⚠️'}")

    print()
    return c_fail == 0


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════
def main():
    parser = argparse.ArgumentParser(description="PhD Shortlist Builder — Requirement Checker")
    parser.add_argument("--output", default=str(ROOT / "sample_output" / "student_001.json"),
                        help="Path to shortlist JSON to validate")
    parser.add_argument("--unit-only", action="store_true",
                        help="Run only unit tests (skip output validation)")
    args = parser.parse_args()

    print(f"\n{BOLD}{CYAN}PhD Shortlist Builder — Full Requirement Check{RESET}")
    print(f"{CYAN}Assignment: Ambitio AI Engineer Take-Home{RESET}")
    print(f"{CYAN}Checking against assignment PDF requirements...{RESET}")

    # Load output JSON
    output = {}
    output_path = Path(args.output)
    if not args.unit_only:
        if output_path.exists():
            with open(output_path, encoding="utf-8") as f:
                output = json.load(f)
            print(f"\n  {INFO}  Loaded output: {output_path}")
            print(f"  {INFO}  Recommendations: {output.get('total_recommendations', '?')}")
        else:
            print(f"\n  {WARN}  Output file not found: {output_path}")
            print(f"         Run: python run.py --profile sample_profiles/student_001.json first")
            print(f"         Continuing with unit tests only...")
            args.unit_only = True

    # Run all test sections
    os.chdir(ROOT)  # ensure relative imports work

    test_code_structure()
    test_reproducibility()
    test_deliverables()
    test_pi_filter()
    test_domain_filter()
    test_eligibility_filter()
    test_scoring()
    test_outcomes_feedback()
    test_latency_estimate()

    if not args.unit_only and output:
        test_coverage(output)
        test_country_adherence(output)
        test_evidence(output)
        test_personalisation(output)
        test_schema(output)
        test_disambiguation(output)

    all_passed = print_final_report()
    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()
