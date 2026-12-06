"""Tests for Module 3 (SkillMatchingAgent) and Module 4 (CandidateClassificationAgent)."""

from app.agents.classifier import CandidateClassificationAgent
from app.agents.skill_matcher import SkillMatchingAgent


def test_skill_matching_and_classification_flow():
    matcher = SkillMatchingAgent()
    classifier = CandidateClassificationAgent()

    strong_profile = {
        "skills": ["Python", "FastAPI", "Machine Learning", "PostgreSQL", "Scikit-learn", "NLP"],
        "experience": ["Built ML APIs with FastAPI and PostgreSQL"],
        "projects": ["Semantic recruitment classifier"],
        "education": ["B.Tech CSE"],
        "experience_years": 2.0,
    }
    res = matcher.match_candidate(
        candidate_profile=strong_profile,
        job_title="AI/ML Engineer",
        job_description="Build FastAPI ML services with PostgreSQL and Scikit-learn",
        required_skills=["Python", "FastAPI", "Machine Learning", "PostgreSQL", "Scikit-learn"],
        nice_to_have_skills=["NLP"],
        min_experience_years=1.0,
    )
    assert res.overall_score >= 72.0
    assert res.skill_coverage_score == 100.0
    assert res.missing_skills == []

    cls = classifier.classify(
        match_score=res.overall_score,
        skill_coverage_score=res.skill_coverage_score,
        missing_fields=[],
        security_flags=[],
    )
    assert cls.category == "Strong Match"
    assert cls.requires_human_decision is True


def test_classifier_flags_security_alert_for_needs_review():
    classifier = CandidateClassificationAgent()
    cls = classifier.classify(
        match_score=95.0,
        skill_coverage_score=100.0,
        missing_fields=[],
        security_flags=["prompt_injection_pattern_1"],
    )
    assert cls.category == "Needs Review"
    assert cls.requires_human_decision is True
