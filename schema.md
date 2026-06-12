# Output JSON Schema

## Top-Level Object

```json
{
  "student_id":           "string — matches input profile student_id",
  "student_name":         "string",
  "generated_at":         "string — ISO 8601 UTC timestamp",
  "pipeline_version":     "string — semver",
  "target_countries":     ["string", ...],
  "target_intake":        { "semester": "string", "year": "integer" },
  "research_interests":   ["string", ...],
  "total_recommendations": "integer",
  "recommendations":      [ ...SupervisorRecommendation... ],
  "metadata": {
    "queries_used":        ["string", ...],
    "filters_applied":     ["string", ...]
  }
}
```

---

## SupervisorRecommendation Object

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | ✅ | Full name of the PI |
| `institution` | string | ✅ | Current institution |
| `country` | string | ✅ | Country of institution (from target list) |
| `department` | string | | Academic department if known |
| `contact_email` | string | | PI email if publicly discoverable |
| `homepage` | string | | PI lab/profile URL |
| `research_focus` | string[] | ✅ | Top 5 research topic keywords (from OpenAlex concepts) |
| `h_index` | integer | | Hirsch-index from OpenAlex |
| `evidence` | Evidence[] | ✅ | Papers and/or grants (at least 1 required) |
| `why_match` | string | ✅ | 2–4 sentence personalised match explanation |
| `tier` | "reach"\|"target"\|"safety" | ✅ | Competitiveness tier |
| `pi_confidence` | "high"\|"medium"\|"low" | ✅ | PI seniority verification confidence |
| `domain_score` | float [0,1] | | How well PI's domain matches student's |
| `relevance_score` | float [0,1] | | Overall ranking score |
| `eligibility_note` | string | | Warning if eligibility restrictions detected |
| `pi_flag` | string | | Human-readable PI verification note |
| `domain_flags` | string[] | | Domain leakage warnings (e.g. "ambiguous_term:trauma") |
| `linked_programs` | Program[] | | Open PhD positions linked to this PI |
| `semantic_scholar_id` | string | | S2 author ID |
| `openalex_id` | string | | OpenAlex author ID (e.g. A5031856973) |

---

## Evidence Object

| Field | Type | Description |
|-------|------|-------------|
| `type` | "paper"\|"grant" | Type of evidence |
| `title` | string | Paper or grant title |
| `year` | integer | Publication/award year |
| `citation_count` | integer | (papers only) |
| `url` | string | DOI URL, ArXiv URL, or S2 paper page |
| `venue` | string | (papers only) Journal or conference name |

---

## Program Object

| Field | Type | Description |
|-------|------|-------------|
| `title` | string | Position or program title |
| `url` | string | Link to position ad |
| `description` | string | Position description |
| `deadline` | string | Application deadline if found |
| `funding` | string | Funding notes |

---

## Tier Definitions

| Tier | Criteria |
|------|----------|
| `reach` | Top 25% by relevance score; typically h-index > 30, top institutions |
| `target` | 25th–65th percentile; strong match, realistic application |
| `safety` | Bottom 35%; good domain fit, lower competition |

---

## Example Record

```json
{
  "name": "David R. Liu",
  "institution": "Harvard University / Broad Institute",
  "country": "USA",
  "department": "Chemistry and Chemical Biology",
  "contact_email": "",
  "homepage": "https://liugroup.us",
  "research_focus": ["base editing", "prime editing", "CRISPR", "protein engineering"],
  "h_index": 96,
  "evidence": [
    {
      "type": "paper",
      "title": "Programmable base editing of A·T to G·C in genomic DNA...",
      "year": 2017,
      "citation_count": 3840,
      "url": "https://doi.org/10.1038/nature24644",
      "venue": "Nature"
    },
    {
      "type": "grant",
      "title": "NIH R01 HG009490 — Expanding the scope and precision of base editing",
      "url": ""
    }
  ],
  "why_match": "Prof. Liu pioneered base editing technology, which directly maps onto your M.Tech thesis on CRISPR-Cas9 variants with reduced off-target activity. Your published work in Nucleic Acids Research on ML-based guide RNA design and your project on high-fidelity SpCas9 variants would complement his lab's ongoing efforts in precise genome modification for therapeutic applications.",
  "tier": "reach",
  "pi_confidence": "high",
  "domain_score": 0.95,
  "relevance_score": 0.88,
  "eligibility_note": "",
  "pi_flag": "",
  "domain_flags": [],
  "linked_programs": [],
  "semantic_scholar_id": "2109222",
  "openalex_id": "A5031856973"
}
```
