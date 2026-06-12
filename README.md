# PhD Shortlist Builder

A system that ingests a student profile and produces a **ranked shortlist of PhD supervisors + programs**, each with paper/grant evidence and a personalised `why_match` blurb.

---

## Quick Start — 100% Free APIs

All three data sources used are completely free:

| Service | Purpose | Cost | Limit |
|---------|---------|------|-------|
| [Semantic Scholar](https://api.semanticscholar.org) | Paper search | FREE | 1 req/s (no key), 10 req/s (free key) |
| [OpenAlex](https://openalex.org) | Author/affiliation data | FREE | ~10 req/s |
| [Groq 2.0 Flash](https://aistudio.google.com) | Query expansion + why_match | FREE | 14,400 req/day |

### Step 1 — Get your free Gemini API key (2 minutes)
1. Go to **https://console.groq.com**
2. Sign in with any Google account
3. Click **"Create API Key"**
4. Copy the key (starts with `AIza...`)

### Step 2 — Get free Semantic Scholar key (optional but recommended)
1. Go to **https://www.semanticscholar.org/product/api**
2. Click **"Get API Key"** — fill in the short form
3. You get a key by email within minutes (raises rate limit from 1→10 req/s)

### Step 3 — Run

```bash
# enter the project
unzip phd_shortlist_builder.zip
cd phd_shortlist_builder

# Install the only dependency (just 'requests', already on most systems)
pip install requests

# Set your free keys
export GROQ_API_KEY=AIzaSy...          # required for personalised why_match
export S2_API_KEY=your_s2_key_here       # optional, speeds things up

# Run end-to-end with one command
python run.py --profile sample_profiles/student_001.json --output sample_output/
```

**Works WITHOUT any API key too** — the heuristic fallback runs with zero keys, using only the free Semantic Scholar + OpenAlex public APIs.

```bash
# Zero-key mode (no LLM, uses smart heuristics)
python run.py --profile sample_profiles/student_001.json
```

### With outcomes feedback (bonus feature)
```bash
python run.py --profile sample_profiles/student_001.json \
              --ingest-outcomes sample_output/sample_outcomes.csv
```

**Target wall-clock: < 15 minutes** on a single laptop. Typical run: 5–10 minutes.

---

## Project Structure

```
phd_shortlist_builder/
├── run.py                        # Entry point — single command
├── requirements.txt
├── sample_profiles/
│   └── student_001.json          # Sample student profile
├── sample_output/
│   └── student_001.json          # Generated shortlist
├── schema.md                     # Output JSON schema
├── DECISIONS.md                  # Design decisions writeup
└── src/
    ├── pipeline.py               # Main orchestrator (9 stages)
    ├── data_sources/
    │   ├── semantic_scholar.py   # S2 paper search
    │   └── openalex.py           # OA author enrichment + country
    ├── filters/
    │   ├── pi_filter.py          # Career-stage + disambiguation
    │   ├── domain_filter.py      # Domain-leakage prevention
    │   └── eligibility_filter.py # Citizenship/residency checks
    ├── scoring/
    │   └── ranker.py             # Multi-signal scoring + tier assignment
    ├── llm/
    │   ├── profile_parser.py     # Query expansion via Claude
    │   └── why_match.py          # Personalised match generation
    ├── outcomes/
    │   └── feedback.py           # Outcome ingestion + weight learning
    └── utils/
        └── logger.py
```

---

## Data Sources

| Source | Used For | Rate Limit | Key Required? |
|--------|----------|-----------|---------------|
| [Semantic Scholar API](https://api.semanticscholar.org) | Paper search, author papers | 1 req/s (free), 10 req/s (key) | Optional |
| [OpenAlex API](https://openalex.org) | Author affiliation, h-index, country | ~10 req/s | No (polite pool) |
| Claude API (Anthropic) | Query expansion, why_match generation | Standard | Yes |

---

## Pipeline Stages

1. **Profile Parsing** — Claude API expands research interests into 8–12 diverse search queries
2. **Paper Search** — Semantic Scholar retrieves papers for each query (50 papers/query)
3. **OpenAlex Enrichment** — Authors extracted from papers; OpenAlex provides institution, country, h-index
4. **PI Disambiguation & Career Filter** — Remove grad students, postdocs, personal fellowship awardees
5. **Domain Leakage Filter** — Compare PI's concept vocabulary to student's discipline clusters; reject cross-domain false matches
6. **Country Filter** — Hard constraint: 100% within target countries
7. **Eligibility Filter** — Detect "UK home only", "EU nationals", "US citizen" restrictions in position ads
8. **Scoring & Ranking** — Multi-signal score: relevance (40%), seniority (20%), evidence (20%), confidence (10%), outcomes (10%)
9. **why_match Generation** — Claude generates specific, personalised match blurbs referencing PI papers

---

## Output Format

See `schema.md` for the full documented schema. Key fields per recommendation:

```json
{
  "name": "Jane Smith",
  "institution": "MIT",
  "country": "USA",
  "contact_email": "",
  "research_focus": ["CRISPR", "gene editing", "base editing"],
  "h_index": 42,
  "evidence": [
    {
      "type": "paper",
      "title": "High-fidelity base editing...",
      "year": 2023,
      "citation_count": 187,
      "url": "https://doi.org/..."
    }
  ],
  "why_match": "Prof. Smith's 2023 work on high-fidelity base editors...",
  "tier": "reach",
  "pi_confidence": "high",
  "domain_score": 0.82,
  "eligibility_note": ""
}
```

---

## Data Quality Challenges Addressed

See `DECISIONS.md` for detailed writeup. Summary:

| Challenge | Approach |
|-----------|----------|
| Same-name collisions | S2 author_id + OA id cross-reference; domain alignment check |
| Career-stage errors | h-index ≥ 5, works ≥ 15, title pattern matching; fellowship detection |
| Domain leakage | OpenAlex concept vocabulary vs student discipline clusters; cross-domain penalty |
| Eligibility restrictions | Regex extraction of UK-home/EU-only/US-citizen patterns from position text |
| Country adherence | Hard filter post-enrichment; OA country_code → canonical name mapping |

---

## Bonus: Outcome Feedback Loop

```bash
python run.py --profile student.json --ingest-outcomes outcomes.csv
```

The system reads outcome CSVs with columns `student_id, supervisor_id, institution, area, sent_at, outcome`.

- **ADMIT/INTERVIEW/POSITIVE_REPLY** → ranking boost for that PI
- **WRONG_PERSON** × 2 → near-blacklist (data quality flag)
- **BOUNCE** → contact quality flag
- Area-level success rates → query prioritisation

Weights persist in `outcomes_db.json` between runs.

---

## Known Limitations

1. **Email extraction**: The system cannot reliably extract PI email addresses from public sources. The `contact_email` field is often empty.
2. **Position/vacancy scraping**: Linked PhD positions are not scraped in this version; OA and S2 don't expose live job ads. FindAPhD/Jobs.ac.uk scraping would add this.
3. **Non-English papers**: Queries are English-only. PIs publishing primarily in German/French may be underrepresented.
4. **Brand-new PIs**: Newly hired assistant professors (< 2 years in role) may not appear in OA/S2 with enough papers to clear PI filters.
5. **Postdoc → PI transitions**: A researcher who was a postdoc last year but is now a PI will have a legacy postdoc hint and may be incorrectly filtered.
