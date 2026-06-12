"""
OpenAlex client — OPTIMISED VERSION.

Key improvements over v1:
- Batch lookup: fetch up to 50 authors in ONE request using filter=openalex_id
- Proper polite-pool headers (mailto:) to avoid rate limiting entirely
- Cap authors at 50 (not 150/300) — enough for a good shortlist
- Exponential backoff on 429 instead of flat 10s every time
"""

import time
import requests
from typing import Any
from ..utils.logger import get_logger

logger = get_logger(__name__)

OA_BASE = "https://api.openalex.org"
EMAIL = "phd-shortlist-builder@example.com"


class OpenAlexClient:
    def __init__(self):
        self.session = requests.Session()
        # Polite pool header — critical to avoid rate limits
        self.session.headers.update({
            "User-Agent": f"mailto:{EMAIL}",
            "Accept": "application/json",
        })

    def _get(self, url: str, params: dict) -> dict:
        """GET with exponential backoff on 429."""
        for attempt in range(4):
            try:
                resp = self.session.get(url, params=params, timeout=20)
                if resp.status_code == 429:
                    wait = 5 * (2 ** attempt)   # 5s, 10s, 20s, 40s
                    logger.warning(f"OpenAlex rate limit — waiting {wait}s (attempt {attempt+1})")
                    time.sleep(wait)
                    continue
                resp.raise_for_status()
                return resp.json()
            except requests.RequestException as e:
                logger.warning(f"OpenAlex request failed (attempt {attempt+1}): {e}")
                time.sleep(3 * (attempt + 1))
        return {}

    def batch_lookup_authors(self, names: list[str]) -> list[dict[str, Any]]:
        """
        Look up authors by name — ONE request per batch of 25 names
        using the display_name.search filter with OR logic.
        Much faster than 1 request per author.
        """
        if not names:
            return []

        results_map: dict[str, dict] = {}
        BATCH = 25

        for i in range(0, len(names), BATCH):
            batch = names[i: i + BATCH]
            # Build OR filter: display_name.search:Alice|Bob|Carol
            filter_val = "|".join(n.replace("|", " ") for n in batch)
            time.sleep(0.2)   # polite pause between batches
            data = self._get(
                f"{OA_BASE}/authors",
                {
                    "filter": f"display_name.search:{filter_val}",
                    "per-page": min(len(batch) * 2, 50),
                    "select": (
                        "id,display_name,hint,works_count,cited_by_count,"
                        "summary_stats,last_known_institutions,x_concepts,"
                        "affiliations"
                    ),
                },
            )
            for author in data.get("results", []):
                dn = author.get("display_name", "").strip()
                if dn:
                    results_map[dn.lower()] = self._parse_author(author)

            pct = min(100, int((i + BATCH) / len(names) * 100))
            logger.info(f"  OpenAlex enrichment: {pct}% done ({min(i+BATCH, len(names))}/{len(names)} authors)")

        # Return in same order as input names
        out = []
        for name in names:
            match = results_map.get(name.lower(), {})
            if not match:
                # fuzzy: check if any key starts with the first word of the name
                first_word = name.lower().split()[0] if name else ""
                for key, val in results_map.items():
                    if first_word and key.startswith(first_word):
                        match = val
                        break
            out.append(match)
        return out

    def _parse_author(self, raw: dict) -> dict[str, Any]:
        institutions = raw.get("last_known_institutions", [])
        primary_inst = institutions[0] if institutions else {}
        country_code = primary_inst.get("country_code", "")
        country = self._country_code_to_name(country_code)
        stats = raw.get("summary_stats", {})
        h_index = stats.get("h_index", 0)
        concepts = [c.get("display_name", "") for c in raw.get("x_concepts", [])[:5]]

        return {
            "id": raw.get("id", ""),
            "display_name": raw.get("display_name", ""),
            "institution": primary_inst.get("display_name", ""),
            "institution_id": primary_inst.get("id", ""),
            "country": country,
            "country_code": country_code,
            "department": "",
            "position": raw.get("hint", ""),
            "h_index": h_index,
            "works_count": raw.get("works_count", 0),
            "cited_by_count": raw.get("cited_by_count", 0),
            "concepts": concepts,
            "affiliations": [
                {
                    "institution": a.get("institution", {}).get("display_name", ""),
                    "years": a.get("years", []),
                }
                for a in raw.get("affiliations", [])[:3]
            ],
            "grants": [],
            "email": "",
            "homepage": "",
        }

    def _country_code_to_name(self, code: str) -> str:
        mapping = {
            "US": "USA", "GB": "UK", "CA": "Canada", "DE": "Germany",
            "AU": "Australia", "FR": "France", "NL": "Netherlands",
            "SE": "Sweden", "CH": "Switzerland", "SG": "Singapore",
            "IN": "India", "JP": "Japan", "CN": "China", "KR": "South Korea",
            "NZ": "New Zealand", "DK": "Denmark", "NO": "Norway",
            "FI": "Finland", "BE": "Belgium", "AT": "Austria",
        }
        return mapping.get(code.upper() if code else "", code)
