"""
WhyMatchGenerator — generates personalised why_match blurbs for each PI.

Requirements from spec:
- Must reference specific PI work that maps onto the student's profile
- NOT generic praise ("Dr X is a great researcher in your field")
- Should be 2-4 sentences
- Should be suitable for use in a cold email introduction

FREE TIER: Uses Groq (llama-3.3-70b-versatile) — ~14,400 free requests/day.
Get key at: https://console.groq.com  → API Keys → Create API Key
Set: export GROQ_API_KEY=gsk_...

Falls back to smart template-based generation if no key is set.
"""

import json
from typing import Any
from ..utils.logger import get_logger
from .profile_parser import GROQ_API_KEY, GROQ_MODEL, _call_groq, _strip_json_fences

logger = get_logger(__name__)


class WhyMatchGenerator:
    BATCH_SIZE = 5

    def generate_batch(
        self,
        pi_records: list[dict[str, Any]],
        student_profile: dict[str, Any],
        parsed_profile: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Generate why_match for all PIs, then assemble final records."""
        results = []
        for i in range(0, len(pi_records), self.BATCH_SIZE):
            batch = pi_records[i : i + self.BATCH_SIZE]
            why_matches = self._generate_why_matches(batch, student_profile, parsed_profile)
            for pi, why in zip(batch, why_matches):
                results.append(self._assemble_record(pi, why))
        return results

    def _generate_why_matches(
        self,
        pis: list[dict],
        student: dict,
        parsed: dict,
    ) -> list[str]:
        if not GROQ_API_KEY:
            return [self._template_why_match(pi, student) for pi in pis]

        pi_summaries = []
        for pi in pis:
            papers_str = "; ".join(
                f"'{p.get('title', '')}' ({p.get('year', '')})"
                for p in pi.get("papers", [])[:3]
            )
            pi_summaries.append({
                "name": pi.get("name", ""),
                "institution": pi.get("institution", ""),
                "research_focus": pi.get("concepts", [])[:5],
                "top_papers": papers_str,
                "grants": pi.get("grants", [])[:2],
            })

        prompt = f"""You are writing personalised why_match blurbs for PhD application cold emails.

Student background:
- Research interests: {student.get('research_interests', [])}
- Key skills: {parsed.get('key_skills', student.get('skills', [])[:6])}
- Thesis/projects: {json.dumps(parsed.get('key_projects', []))}
- Notes: {parsed.get('notes', '')[:200]}

For each of the {len(pis)} supervisors below, write a specific, personalised 2-3 sentence
why_match that:
1. References at least one specific paper title or research area of the PI
2. Connects it to a specific skill or project of the student
3. Is honest — do NOT make things up
4. Is suitable for a cold email introduction

Supervisors:
{json.dumps(pi_summaries, indent=2)}

Return a JSON array of exactly {len(pis)} strings, one why_match per supervisor (same order).
Return ONLY the JSON array, no explanation, no markdown fences."""

        try:
            text = _call_groq(prompt, max_tokens=2000)
            text = _strip_json_fences(text)
            why_matches = json.loads(text)
            if isinstance(why_matches, list) and len(why_matches) == len(pis):
                return why_matches
            logger.warning("Groq returned wrong number of why_matches; using templates")
        except Exception as e:
            logger.warning(f"Groq why_match failed: {e}. Using templates.")

        return [self._template_why_match(pi, student) for pi in pis]

    def _template_why_match(self, pi: dict, student: dict) -> str:
        """Fallback template-based why_match (no API needed)."""
        papers = pi.get("papers", [])
        paper_title = papers[0].get("title", "") if papers else ""
        concepts = pi.get("concepts", [])
        interests = student.get("research_interests", [])

        if paper_title and interests:
            return (
                f"Prof. {pi.get('name', '')} works on "
                f"{concepts[0] if concepts else 'related topics'}, "
                f"including recent work on '{paper_title[:60]}'. "
                f"This aligns closely with my background in "
                f"{interests[0] if interests else 'your research area'}."
            )
        return (
            f"Prof. {pi.get('name', '')} at {pi.get('institution', '')} "
            f"works on topics that overlap with my research interests."
        )

    def _assemble_record(self, pi: dict, why_match: str) -> dict:
        """Build the final clean output record."""
        papers = pi.get("papers", [])
        evidence = []
        for p in papers[:3]:
            evidence.append({
                "type": "paper",
                "title": p.get("title", ""),
                "year": p.get("year"),
                "citation_count": p.get("citationCount", 0),
                "url": p.get("url", "") or self._build_paper_url(p),
                "venue": p.get("venue", ""),
            })
        for g in pi.get("grants", [])[:2]:
            evidence.append({"type": "grant", "title": str(g), "url": ""})

        return {
            "name": pi.get("name", ""),
            "institution": pi.get("institution", ""),
            "country": pi.get("country", ""),
            "department": pi.get("department", ""),
            "contact_email": pi.get("contact_email", ""),
            "homepage": pi.get("homepage", ""),
            "research_focus": pi.get("concepts", [])[:5],
            "h_index": pi.get("h_index", 0),
            "evidence": evidence,
            "why_match": why_match,
            "tier": pi.get("tier", "target"),
            "pi_confidence": pi.get("pi_confidence", "medium"),
            "domain_score": round(pi.get("domain_score", 0), 3),
            "relevance_score": pi.get("_score", 0),
            "eligibility_note": pi.get("eligibility_note", ""),
            "pi_flag": pi.get("pi_flag", ""),
            "domain_flags": pi.get("domain_flags", []),
            "linked_programs": pi.get("linked_positions", []),
            "semantic_scholar_id": pi.get("semantic_scholar_id", ""),
            "openalex_id": pi.get("openalex_id", ""),
        }

    def _build_paper_url(self, paper: dict) -> str:
        ext = paper.get("externalIds", {}) or {}
        if doi := ext.get("DOI", ""):
            return f"https://doi.org/{doi}"
        if arxiv := ext.get("ArXiv", ""):
            return f"https://arxiv.org/abs/{arxiv}"
        if pid := paper.get("paperId", ""):
            return f"https://semanticscholar.org/paper/{pid}"
        return ""
