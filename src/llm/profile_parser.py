"""
ProfileParser — uses Groq FREE API to expand the student profile into queries.

FREE TIER: Groq gives ~14,400 requests/day FREE with fast LLaMA 3 models.
Get your free key at: https://console.groq.com  → API Keys → Create
Set it as: export GROQ_API_KEY=gsk_...

IMPORTANT FIX: The heuristic fallback now generates SHORT queries (3-5 words)
that Semantic Scholar actually finds results for. Long queries like
"CRISPR gene editing and base editing CRISPR-Cas9" return 0 results.
"""

import os
import json
import requests
from typing import Any
from ..utils.logger import get_logger

logger = get_logger(__name__)

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "llama-3.3-70b-versatile"


def _call_groq(prompt: str, max_tokens: int = 1500) -> str:
    resp = requests.post(
        GROQ_URL,
        headers={
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": GROQ_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": 0.3,
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def _strip_json_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        inner = lines[1:-1] if lines[-1].strip() == "```" else lines[1:]
        text = "\n".join(inner)
    return text.strip()


class ProfileParser:
    def parse(self, student_profile: dict[str, Any]) -> dict[str, Any]:
        if GROQ_API_KEY:
            logger.info(f"Using Groq free API ({GROQ_MODEL}) for profile parsing")
            return self._llm_parse(student_profile)
        logger.info("No GROQ_API_KEY — using heuristic profile parser")
        return self._heuristic_parse(student_profile)

    def _llm_parse(self, profile: dict) -> dict:
        prompt = f"""You are helping build a PhD supervisor shortlist for a student.

Student Profile:
{json.dumps(profile, indent=2)}

Return a JSON object with these fields:
- "research_interests": list of 3-5 clean research interest strings
- "queries": list of exactly 6 Semantic Scholar search queries.
  IMPORTANT: Each query must be 2-4 words ONLY. Short queries return results.
  Example good queries: ["CRISPR base editing", "protein directed evolution",
  "RNA therapeutics delivery", "synthetic biology metabolic", 
  "computational genomics machine learning", "gene therapy AAV"]
  BAD queries (too long, return 0 results): "CRISPR gene editing and base editing PhD"
- "key_skills": list of 5-8 most distinctive technical skills
- "key_projects": list of 2-3 most impressive projects as objects with title and description
- "institution_tier": "top10" or "top50" or "any"
- "notes": key constraints from the intro call

Return ONLY valid JSON. No markdown fences. No explanation."""

        try:
            text = _call_groq(prompt, max_tokens=1000)
            text = _strip_json_fences(text)
            result = json.loads(text)
            # Validate queries are short
            result["queries"] = [" ".join(q.split()[:5]) for q in result.get("queries", [])]
            return result
        except Exception as e:
            logger.warning(f"Groq profile parse failed: {e}. Using heuristic.")
            return self._heuristic_parse(profile)

    def _heuristic_parse(self, profile: dict) -> dict:
        """
        Build SHORT 2-4 word queries that actually return results from S2.
        The previous version built long queries like
        'CRISPR gene editing and base editing CRISPR-Cas9' which return 0 papers.
        """
        interests = profile.get("research_interests", [])
        skills = profile.get("skills", [])[:6]

        queries = []

        # Extract 2-3 key words from each interest — short = better for S2
        for interest in interests[:5]:
            words = [w for w in interest.split() if len(w) > 3
                     and w.lower() not in {"and", "the", "for", "with", "using"}]
            short = " ".join(words[:3])
            if short and short not in queries:
                queries.append(short)

        # Add skill-based queries
        priority_skills = ["CRISPR", "protein engineering", "RNA therapeutics",
                           "machine learning genomics", "synthetic biology",
                           "gene editing", "base editing", "directed evolution"]
        for skill in priority_skills:
            if len(queries) >= 6:
                break
            skill_lower = skill.lower()
            profile_text = json.dumps(profile).lower()
            if skill_lower in profile_text and skill not in queries:
                queries.append(skill)

        # Fallback generic queries if still < 6
        fallbacks = ["CRISPR Cas9", "gene editing", "protein engineering",
                     "RNA delivery", "synthetic biology", "computational biology"]
        for fb in fallbacks:
            if len(queries) >= 6:
                break
            if fb not in queries:
                queries.append(fb)

        return {
            "research_interests": interests,
            "queries": queries[:6],
            "key_skills": skills,
            "key_projects": [
                {"title": p.get("title", ""), "description": p.get("description", "")}
                for p in profile.get("projects", [])[:3]
            ],
            "institution_tier": "top50",
            "notes": profile.get("intro_call_summary", ""),
        }
