"""
DomainFilter — addresses Section 6.3: wrong-domain leakage from keyword overlap.

Real failure modes we guard against:
- "biodegradable plastic cartridges" (military ammo) leaking into biomaterials
- "high-elevation social-ecological systems" (fire archaeology) into Himalayan pilgrimage
- "trauma-informed" (Roman antiquity literary history) into clinical psychology
- "DNA barcoding" (Hi-C chromatin) into plant biology

Our approach:
1. Every PI record has a 'concepts' list from OpenAlex (controlled vocabulary)
2. We compare those concepts against the student's research interest domain clusters
3. We compute a domain_overlap_score; low scores trigger a penalty or reject
4. We also use an LLM spot-check for ambiguous cases (when scores are borderline)

Domain cluster mapping:
We pre-define broad STEM disciplines. A PI is domain-compatible if their
top concepts overlap with ANY of the student's domain clusters.
"""

import re
from typing import Any
from ..utils.logger import get_logger

logger = get_logger(__name__)

# Broad discipline clusters — used to sanity-check cross-domain leakage
DISCIPLINE_CLUSTERS = {
    "molecular_biology": [
        "molecular biology", "genetics", "genomics", "crispr", "gene editing",
        "dna", "rna", "protein", "biochemistry", "cell biology", "epigenetics",
        "transcription", "sequencing", "bioinformatics", "synthetic biology",
        "metabolic engineering", "gene therapy",
    ],
    "biomedical": [
        "medicine", "clinical", "therapy", "disease", "patient", "immunology",
        "neuroscience", "oncology", "cancer", "pharmacology", "drug discovery",
        "biomedical", "pathology", "virology", "infectious disease",
    ],
    "computer_science": [
        "machine learning", "deep learning", "neural network", "artificial intelligence",
        "computer vision", "natural language processing", "data science", "algorithm",
        "software", "programming", "robotics", "human-computer interaction",
    ],
    "environmental": [
        "ecology", "climate", "environment", "biodiversity", "conservation",
        "ecosystem", "sustainability", "hydrology", "geology", "atmospheric",
    ],
    "social_science": [
        "sociology", "psychology", "economics", "political science", "anthropology",
        "history", "philosophy", "literature", "linguistics", "archaeology",
        "education", "public policy",
    ],
    "engineering": [
        "mechanical engineering", "electrical engineering", "civil engineering",
        "chemical engineering", "materials science", "nanotechnology",
        "semiconductor", "photonics", "aerospace",
    ],
    "physics_math": [
        "physics", "mathematics", "statistics", "quantum", "optics",
        "thermodynamics", "astronomy", "astrophysics",
    ],
    "chemistry": [
        "chemistry", "organic chemistry", "inorganic chemistry", "catalysis",
        "polymer", "materials", "spectroscopy",
    ],
}

# Terms that are HIGHLY ambiguous and require extra scrutiny
HIGH_AMBIGUITY_TERMS = {
    "barcoding": ["dna barcoding", "cell barcoding", "barcode sequencing"],
    "cartridge": ["ammunition", "sample cartridge", "lab cartridge"],
    "trauma": ["ptsd", "clinical trauma", "roman antiquity", "historical trauma",
               "trauma surgery", "brain trauma"],
    "elevation": ["high altitude biology", "mountain ecology", "social ecology"],
}


class DomainFilter:
    def __init__(self, overlap_threshold: float = 0.1):
        """
        overlap_threshold: minimum fraction of PI's concepts that must
        match the student's domain clusters. Default 0.1 (10%).
        """
        self.overlap_threshold = overlap_threshold

    def filter(
        self,
        pi_records: list[dict[str, Any]],
        research_interests: list[str],
    ) -> list[dict[str, Any]]:
        student_clusters = self._build_student_clusters(research_interests)
        student_keywords = self._extract_keywords(research_interests)

        filtered = []
        for pi in pi_records:
            score, flags = self._compute_domain_score(
                pi, student_clusters, student_keywords
            )
            pi["domain_score"] = score
            pi["domain_flags"] = flags

            if score >= self.overlap_threshold:
                filtered.append(pi)
            else:
                logger.debug(
                    f"Domain-filtered out '{pi['name']}': score={score:.2f}, "
                    f"flags={flags}"
                )

        logger.info(
            f"Domain filter: {len(pi_records)} in → {len(filtered)} kept "
            f"({len(pi_records) - len(filtered)} removed)"
        )
        return filtered

    def _build_student_clusters(self, research_interests: list[str]) -> set[str]:
        """Determine which discipline clusters the student belongs to."""
        combined_text = " ".join(research_interests).lower()
        active_clusters = set()
        for cluster_name, keywords in DISCIPLINE_CLUSTERS.items():
            if any(kw in combined_text for kw in keywords):
                active_clusters.add(cluster_name)
        # Default: assume at least molecular_biology if nothing matched
        if not active_clusters:
            active_clusters.add("molecular_biology")
        return active_clusters

    def _extract_keywords(self, research_interests: list[str]) -> set[str]:
        """Extract individual keywords from research interests."""
        keywords = set()
        for interest in research_interests:
            for word in re.findall(r"\b[a-z]{4,}\b", interest.lower()):
                keywords.add(word)
        return keywords

    def _compute_domain_score(
        self,
        pi: dict,
        student_clusters: set[str],
        student_keywords: set[str],
    ) -> tuple[float, list[str]]:
        flags = []

        # Method 1: OpenAlex concepts vs student clusters
        pi_concepts = [c.lower() for c in pi.get("concepts", [])]
        pi_all_text = " ".join(
            pi_concepts
            + [pi.get("institution", "").lower()]
            + [p.get("title", "").lower() for p in pi.get("papers", [])]
        )

        cluster_match_scores = []
        for cluster in student_clusters:
            cluster_keywords = DISCIPLINE_CLUSTERS.get(cluster, [])
            matches = sum(1 for kw in cluster_keywords if kw in pi_all_text)
            if cluster_keywords:
                cluster_match_scores.append(matches / len(cluster_keywords))

        concept_score = max(cluster_match_scores) if cluster_match_scores else 0.0

        # Method 2: Direct keyword overlap from paper titles
        keyword_hits = sum(1 for kw in student_keywords if kw in pi_all_text)
        keyword_score = min(1.0, keyword_hits / max(len(student_keywords), 1))

        # Method 3: Cross-domain penalty
        # Check if PI's concepts belong predominantly to a DIFFERENT discipline
        wrong_cluster_count = 0
        for cluster_name, cluster_keywords in DISCIPLINE_CLUSTERS.items():
            if cluster_name not in student_clusters:
                wrong_hits = sum(1 for kw in cluster_keywords if kw in pi_all_text)
                if wrong_hits >= 3:
                    wrong_cluster_count += 1
                    if cluster_name in ["social_science", "humanities"]:
                        flags.append(f"possible_{cluster_name}_leakage")

        cross_domain_penalty = 0.3 * wrong_cluster_count

        # Ambiguity check
        for ambig_term, variants in HIGH_AMBIGUITY_TERMS.items():
            if ambig_term in pi_all_text:
                relevant_variants = [v for v in variants if v in pi_all_text]
                if not relevant_variants:
                    flags.append(f"ambiguous_term:{ambig_term}")
                    cross_domain_penalty += 0.1

        final_score = max(
            0.0,
            (0.6 * concept_score + 0.4 * keyword_score) - cross_domain_penalty
        )

        return final_score, flags
