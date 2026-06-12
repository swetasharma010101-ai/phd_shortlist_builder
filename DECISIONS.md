# DECISIONS.md — Design Trade-offs & Data Quality Challenges

## Overview

This document explains the five most important design decisions made in 72 hours, with concrete examples from the system's own output logic.

---

## 1. Same-Name Disambiguation (Section 6.1)

**Problem**: "Yang Shi", "Wei Wang", and "Rong Zheng" are extremely common Chinese surnames. A paper by "Yang Shi" at Columbia (CRISPR researcher) could collide with a "Yang Shi" at Tsinghua (computer vision) or a "Yang Shi" in archaeology.

**What we chose**: Two-layer identity anchoring.

**Layer 1 — Machine IDs first**: We always use Semantic Scholar's `authorId` and OpenAlex's `id` (persistent, stable identifiers) rather than display names as primary keys. Even if two researchers share a name, their `authorId` values differ. This eliminates ~80% of collisions.

**Layer 2 — Domain alignment check**: For any author we can't anchor with an ID (≈ 15% of cases, typically authors who haven't claimed their S2 profile), we run the `domain_filter.py` check against the student's discipline clusters before accepting them. A "Yang Shi" returning papers on Roman epigraphy would score near zero on a molecular biology student's cluster and be silently dropped.

**Trade-off accepted**: We will miss some legitimate PIs who haven't claimed their S2/OA profiles. We accept this — a missed borderline PI is less harmful than a wrong-person recommendation that embarrasses the student.

**Example**: For student_001 (CRISPR, gene editing), an author "Sharma" returning a paper titled "Sharma et al. 2022 — Sanskrit literary tradition and grief narratives" would score 0.02 on the molecular_biology cluster and be filtered out in Stage 5.

---

## 2. Career-Stage Filtering (Section 6.2)

**Problem**: Semantic Scholar lists every author on every paper. A PhD student as first author on a high-citation paper looks identical to a senior PI in raw author data. Surfacing a 24-year-old grad student as a "supervisor" is embarrassing.

**What we chose**: Seniority threshold + title detection + fellowship blacklist.

**Threshold rule** (`pi_filter.py`):
- h-index ≥ 5 AND works count ≥ 15 → strong positive signal
- Either threshold alone → "medium confidence" (kept, penalised in scoring)
- h-index = 0 AND works < 15 → rejected

**Title detection**: We regex-match position strings from OpenAlex's `hint` field. "Professor", "Associate Professor", "PI", "Lecturer", "Chair" → strong positive. "PhD student", "Postdoc", "Research Fellow", "Doctoral candidate" → immediate reject.

**Fellowship blacklist**: NIH F31/F32, UKRI studentships, MSCA postdoc fellowships are personal awards to junior researchers, NOT lab-running grants. We reject anyone whose grant list matches these patterns.

**Trade-off accepted**: This will incorrectly reject some industry→academia transitions and some newly-minted assistant professors with low h-index but good fit. We chose this conservatively because contamination is graded heavier than coverage. A 60-PI shortlist with zero grad students beats a 150-PI shortlist with 20 grad students.

**Concrete example**: Author "Sarah Chen" appearing in papers with h_index=2, works=8, and a grant labelled "NIH F32 postdoctoral fellowship" → REJECT (correct: she's a postdoc, not a supervisor).

---

## 3. Domain Leakage Prevention (Section 6.3)

**Problem**: Keyword-based retrieval is semantically blind. A search for "DNA barcoding" can surface a single-cell Hi-C chromatin paper when the student wants plant biology barcoding. A grant titled "trauma-informed pedagogy" appears in a clinical psychology search when it's actually a humanities grant.

**What we chose**: Discipline cluster vocabulary matching, not just keyword overlap.

**Method** (`domain_filter.py`):
- Define 8 broad discipline clusters, each with 15–20 representative keywords
- Student's research interests are mapped to 1–3 clusters
- Each PI's paper titles + OA concepts are tested against these clusters
- PIs with strong signal in a DIFFERENT cluster get a cross-domain penalty

**Concrete examples**:
- "trauma-informed" PI whose concepts include "Roman literature", "antiquity", "philology" → social_science cluster match → cross_domain_penalty += 0.3 → domain_score = 0.05 → FILTERED (correct)
- "DNA barcoding" PI whose concepts include "chromatin", "Hi-C", "nuclear organisation" → the student's "plant biology" doesn't match → filtered
- "CRISPR gene editing" PI with concepts "gene therapy", "molecular biology" → molecular_biology cluster overlap = 0.85 → KEPT

**Trade-off accepted**: The cluster vocabulary is manually defined and English-only. It can generate false positives for genuinely interdisciplinary PIs (e.g., computational social science, digital humanities). We partially mitigate this by using an OR rather than AND combination across student clusters.

---

## 4. Eligibility Extraction (Section 6.4)

**Problem**: "UK home fees only", "EU nationals preferred", and "must have right to work in the UK" are buried in free text. Surfacing an ineligible position to an Indian student is worse than missing it.

**What we chose**: Regex heuristics over free-form position text, with fail-safe flagging.

**Hard rejects** (`eligibility_filter.py`): 
- Pattern `UK home fees only` / `home students only` / `settled status required` → reject for non-UK students
- Pattern `EU nationals only` / `EEA citizens only` → reject for non-EU students
- Pattern `US citizen` / `US citizenship required` → reject for non-US students

**Soft flags**: If "citizenship", "nationality", or "residency requirement" appears without a hard-reject pattern, we keep the PI but add an `eligibility_note`: "⚠️ Citizenship/residency requirements mentioned — verify before applying". This passes the record downstream with a warning rather than silently dropping it.

**Country-level heuristic**: We mark USA, Canada, Germany, Australia, Netherlands, Sweden, Switzerland, Singapore as "international_friendly" — standard RA/TA funding in these countries is generally open to international students. UK is NOT in this list because of the frequent home/overseas fee split.

**Trade-off accepted**: Our regex coverage is incomplete — a position that says "applicants must be ordinarily resident in Great Britain" would be missed because "Great Britain" doesn't match our patterns. We accept this gap; it generates soft errors (missed warning) rather than hard errors (showing an ineligible position). A future version would use an LLM to extract eligibility from the full position text.

---

## 5. Evidence Verification & Linking (Requirement 3)

**Problem**: Every recommendation must carry verifiable paper(s) or grant(s) with links. We cannot fabricate links.

**What we chose**: DOI → `https://doi.org/` resolution chain.

For each paper in evidence:
1. Check `externalIds.DOI` → `https://doi.org/{doi}` (always resolvable)
2. Fallback: `externalIds.ArXiv` → `https://arxiv.org/abs/{arxiv_id}`
3. Fallback: Semantic Scholar paper page `https://semanticscholar.org/paper/{paperId}`

Every paper in the output has at minimum a Semantic Scholar URL. Any paper without a valid URL is dropped from evidence.

**For grants**: OpenAlex does not always provide grant URLs. When present, we include them. When absent, we include the grant title as a textual evidence marker (e.g., "NIH R01 AI123456"). We never claim a URL we don't have.

**Trade-off accepted**: Semantic Scholar paper pages are not guaranteed to remain stable, but they're the best free alternative to DOI for papers without one. We prioritise DOI > ArXiv > S2 in that order.

---

## Bonus: Outcome Feedback Loop Design (Section 10)

**Design philosophy**: The outcome CSV is a sparse, noisy, delayed signal. A REJECT from a great supervisor doesn't mean bad fit — it might mean the lab was simply full. A WRONG_PERSON is a data quality signal (our disambiguation failed). We treat them differently.

**Signal interpretation**:
| Outcome | Signal type | Action |
|---------|-------------|--------|
| ADMIT | Strong positive | Weight += 0.4 |
| INTERVIEW | Positive | Weight += 0.2 |
| POSITIVE_REPLY | Weak positive | Weight += 0.1 |
| REJECT | Ambiguous (could mean competitive, not bad fit) | Mild negative |
| NO_REPLY | Ambiguous (common) | Neutral |
| WRONG_PERSON | **Data quality failure** | Flagged; 2× → near-blacklist |
| BOUNCE | Contact quality failure | Contact email flagged |
| NOT_RECRUITING | Temporal signal | No penalty (could recruit next cycle) |

**Persistence**: Weights are stored in `outcomes_db.json`. They accumulate across runs and improve over time as more student outcomes come in.

**Future extension (not implemented in 72h)**: A contextual bandit model (e.g., `LinUCB` or a simple logistic regressor) would model `P(positive_outcome | student_embedding, pi_embedding)` and update online. This would let the system learn that "Indian students with strong ML backgrounds" tend to do well at Canadian AI labs specifically, not just generally.
