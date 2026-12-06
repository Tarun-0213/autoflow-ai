"""Module 3: AI Skill Matching Agent (Sentence Transformers + Scikit-learn Cosine Similarity)."""

from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.config import get_settings


@dataclass
class SkillMatchResult:
    """Explainable skill matching output."""

    overall_score: float
    semantic_score: float
    skill_coverage_score: float
    experience_score: float
    matched_skills: list[str]
    missing_skills: list[str]
    matched_nice_to_have: list[str]
    explanation: dict[str, Any]


class SkillMatchingAgent:
    """
    Compares candidate skills and resume profile against a Job Description using
    Sentence Transformers embeddings + scikit-learn cosine similarity.
    Automatically falls back to TF-IDF cosine similarity if model weights are offline.
    """

    _shared_model: Any = None
    _model_load_attempted: bool = False

    def __init__(self) -> None:
        self.settings = get_settings()

    def _get_transformer_model(self) -> Any:
        if not self.settings.use_local_transformer:
            return None
        if SkillMatchingAgent._model_load_attempted:
            return SkillMatchingAgent._shared_model

        SkillMatchingAgent._model_load_attempted = True
        try:
            from sentence_transformers import SentenceTransformer

            SkillMatchingAgent._shared_model = SentenceTransformer(
                self.settings.embedding_model_name
            )
        except Exception:
            SkillMatchingAgent._shared_model = None
        return SkillMatchingAgent._shared_model

    def compute_similarity_matrix(self, texts_a: list[str], texts_b: list[str]) -> tuple[np.ndarray, str]:
        """Return pairwise cosine similarity matrix and backend name used."""
        model = self._get_transformer_model()
        if model is not None:
            emb_a = model.encode(texts_a, normalize_embeddings=True)
            emb_b = model.encode(texts_b, normalize_embeddings=True)
            sim = cosine_similarity(emb_a, emb_b)
            return sim, f"sentence-transformers:{self.settings.embedding_model_name}"

        # Offline-safe fallback using scikit-learn TF-IDF character+word n-grams
        vectorizer = TfidfVectorizer(analyzer="word", ngram_range=(1, 2), stop_words="english")
        try:
            combined = texts_a + texts_b
            tfidf = vectorizer.fit_transform(combined)
            mat_a = tfidf[: len(texts_a)]
            mat_b = tfidf[len(texts_a) :]
            sim = cosine_similarity(mat_a, mat_b)
        except ValueError:
            sim = np.zeros((len(texts_a), len(texts_b)))
        return sim, "sklearn-tfidf-cosine-fallback"

    def match_candidate(
        self,
        candidate_profile: dict[str, Any],
        job_title: str,
        job_description: str,
        required_skills: list[str],
        nice_to_have_skills: list[str] | None = None,
        min_experience_years: float = 0.0,
    ) -> SkillMatchResult:
        """Compute an explainable match score between candidate and job description."""
        candidate_skills = [s.strip() for s in candidate_profile.get("skills", []) if s.strip()]
        nice_skills = [s.strip() for s in (nice_to_have_skills or []) if s.strip()]

        # 1. Semantic document-level similarity (candidate summary vs JD)
        candidate_summary = (
            f"Skills: {', '.join(candidate_skills)}. "
            f"Experience: {' '.join(candidate_profile.get('experience', []))}. "
            f"Projects: {' '.join(candidate_profile.get('projects', []))}. "
            f"Education: {' '.join(candidate_profile.get('education', []))}."
        )
        jd_full = f"{job_title}. {job_description}. Required skills: {', '.join(required_skills)}."
        doc_sim_matrix, backend_used = self.compute_similarity_matrix([candidate_summary], [jd_full])
        raw_semantic = float(doc_sim_matrix[0][0]) if doc_sim_matrix.size else 0.0
        # Calibrate cosine score to intuitive 0-100 scale
        semantic_score = round(min(100.0, max(0.0, raw_semantic * 115.0)), 2)

        # 2. Skill-level matching (exact + semantic similarity >= 0.62)
        matched_skills: list[str] = []
        missing_skills: list[str] = []
        skill_pair_details: list[dict[str, Any]] = []

        if required_skills and candidate_skills:
            skill_sim_matrix, _ = self.compute_similarity_matrix(required_skills, candidate_skills)
            cand_lower_map = {s.lower(): s for s in candidate_skills}

            for idx, req in enumerate(required_skills):
                req_low = req.lower()
                if req_low in cand_lower_map or any(
                    req_low in c or c in req_low for c in cand_lower_map
                ):
                    matched_skills.append(req)
                    skill_pair_details.append(
                        {"required": req, "matched_with": req, "similarity": 1.0, "method": "exact"}
                    )
                else:
                    best_idx = int(np.argmax(skill_sim_matrix[idx]))
                    best_sim = float(skill_sim_matrix[idx][best_idx])
                    if best_sim >= 0.62:
                        matched_skills.append(req)
                        skill_pair_details.append(
                            {
                                "required": req,
                                "matched_with": candidate_skills[best_idx],
                                "similarity": round(best_sim, 3),
                                "method": "semantic",
                            }
                        )
                    else:
                        missing_skills.append(req)
                        skill_pair_details.append(
                            {
                                "required": req,
                                "matched_with": None,
                                "similarity": round(best_sim, 3),
                                "method": "missing",
                            }
                        )
        elif required_skills:
            missing_skills = list(required_skills)

        skill_coverage_score = (
            round((len(matched_skills) / len(required_skills)) * 100.0, 2)
            if required_skills
            else semantic_score
        )

        # Nice-to-have bonus tracking
        cand_lower_set = {s.lower() for s in candidate_skills}
        matched_nice = [
            s for s in nice_skills if s.lower() in cand_lower_set or any(s.lower() in c for c in cand_lower_set)
        ]

        # 3. Experience alignment score
        cand_exp = float(candidate_profile.get("experience_years", 0.0) or 0.0)
        if min_experience_years <= 0:
            experience_score = 100.0
        else:
            ratio = min(1.2, cand_exp / min_experience_years)
            experience_score = round(min(100.0, ratio * 100.0), 2)

        # Weighted overall score (transparent weights)
        # 55% Required Skill Coverage + 30% Semantic Similarity + 15% Experience Alignment
        nice_bonus = min(5.0, len(matched_nice) * 1.5)
        overall = min(
            100.0,
            round(
                0.55 * skill_coverage_score
                + 0.30 * semantic_score
                + 0.15 * experience_score
                + nice_bonus,
                2,
            ),
        )

        explanation = {
            "scoring_formula": "0.55 * skill_coverage + 0.30 * semantic_similarity + 0.15 * experience_alignment + nice_to_have_bonus(max 5)",
            "embedding_backend": backend_used,
            "candidate_experience_years": cand_exp,
            "required_min_experience_years": min_experience_years,
            "matched_nice_to_have_skills": matched_nice,
            "skill_breakdown": skill_pair_details,
            "summary": (
                f"Matched {len(matched_skills)}/{len(required_skills)} required skills "
                f"({skill_coverage_score:.1f}% coverage), semantic similarity {semantic_score:.1f}%, "
                f"experience alignment {experience_score:.1f}%."
            ),
        }

        return SkillMatchResult(
            overall_score=overall,
            semantic_score=semantic_score,
            skill_coverage_score=skill_coverage_score,
            experience_score=experience_score,
            matched_skills=matched_skills,
            missing_skills=missing_skills,
            matched_nice_to_have=matched_nice,
            explanation=explanation,
        )
