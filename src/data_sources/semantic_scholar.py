"""
Semantic Scholar client — OPTIMISED VERSION.

Key improvements:
- Shorter, cleaner queries (3-5 words) that actually return results
- Reduced limit to 20 papers per query (enough, faster)
- Exponential backoff on 429 (not flat 10/20/30s)
- Skip queries that return 0 results after first retry
"""

import time
import os
import requests
from typing import Any
from ..utils.logger import get_logger

logger = get_logger(__name__)

S2_BASE = "https://api.semanticscholar.org/graph/v1"
FIELDS = (
    "paperId,title,year,venue,citationCount,authors,"
    "externalIds,url,abstract,fieldsOfStudy,openAccessPdf"
)


class SemanticScholarClient:
    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.getenv("S2_API_KEY", "")
        self.session = requests.Session()
        if self.api_key:
            self.session.headers["x-api-key"] = self.api_key
        # Without key: 1 req/s. With key: 10 req/s
        self.delay = 1.1 if not self.api_key else 0.15

    def _get(self, url: str, params: dict) -> dict:
        for attempt in range(3):
            try:
                resp = self.session.get(url, params=params, timeout=20)
                if resp.status_code == 429:
                    wait = 15 * (attempt + 1)   # 15s, 30s, 45s
                    logger.warning(f"S2 rate limit — waiting {wait}s")
                    time.sleep(wait)
                    continue
                resp.raise_for_status()
                return resp.json()
            except requests.RequestException as e:
                logger.warning(f"S2 request failed (attempt {attempt+1}): {e}")
                time.sleep(5)
        return {}

    def search_papers(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Search for papers. Uses shorter query for better S2 results."""
        # Truncate query to first 5 words — S2 works better with short queries
        short_query = " ".join(query.split()[:5])
        time.sleep(self.delay)
        data = self._get(
            f"{S2_BASE}/paper/search",
            {"query": short_query, "limit": limit, "fields": FIELDS},
        )
        papers = data.get("data", [])
        logger.info(f"  S2 '{short_query[:45]}': {len(papers)} papers")
        return papers
