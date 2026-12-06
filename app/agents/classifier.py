"""Module 4: Candidate Classification Agent (Explainable & Human-in-the-Loop Safe)."""

from dataclasses import dataclass
from typing import Any


CATEGORIES = ("Strong Match", "Potential Match", "Needs Review", "Not Aligned")


@dataclass
class ClassificationResult:
    """Transparent classification outcome with human-review guardrails."""

    category: str
    rationale: str
    criteria_evaluated: dict[str, Any]
    recommended_draft_type: str
    requires_human_decision: bool = True


class CandidateClassificationAgent:
    """
    Categorizes applications into:
      - Strong Match
      - Potential Match
      - Needs Review
      - Not Aligned

    Design guardrail: NEVER makes autonomous final hiring or rejection decisions.
    """

    def classify(
        self,
        match_score: float,
        skill_coverage_score: float,
        missing_fields: list[str],
        security_flags: list[str],
    ) -> ClassificationResult:
        """Apply transparent rules to classify an application for recruiter triage."""
        if security_flags or "readable_resume_content" in missing_fields:
            category = "Needs Review"
            rationale = (
                "Flagged for manual recruiter review due to missing/unreadable resume data "
                "or security/prompt-injection alerts."
            )
            draft_type = "missing_info_request"
        elif len(missing_fields) >= 3:
            category = "Needs Review"
            rationale = (
                f"Candidate is missing key profile fields ({', '.join(missing_fields)}); "
                "recruiter review and follow-up recommended before scoring final fit."
            )
            draft_type = "missing_info_request"
        elif match_score >= 72.0 and skill_coverage_score >= 65.0:
            category = "Strong Match"
            rationale = (
                f"High overall match ({match_score:.1f}%) and strong required skill coverage "
                f"({skill_coverage_score:.1f}%). Recommended for human interview shortlist review."
            )
            draft_type = "interview_invitation"
        elif match_score >= 48.0:
            category = "Potential Match"
            rationale = (
                f"Moderate match ({match_score:.1f}%). Candidate demonstrates relevant core skills "
                "with some gaps; recommended for recruiter screening."
            )
            draft_type = "acknowledgment"
        elif match_score >= 30.0:
            category = "Needs Review"
            rationale = (
                f"Borderline match ({match_score:.1f}%). Transferable skills or non-standard "
                "resume structure should be checked by a human recruiter."
            )
            draft_type = "acknowledgment"
        else:
            category = "Not Aligned"
            rationale = (
                f"Low role alignment ({match_score:.1f}%). Logged for recruiter confirmation "
                "— no automated rejection is ever sent without human approval."
            )
            draft_type = "polite_hold"

        criteria = {
            "match_score": match_score,
            "skill_coverage_score": skill_coverage_score,
            "missing_fields": missing_fields,
            "security_flags": security_flags,
            "thresholds": {
                "Strong Match": "match_score >= 72 and skill_coverage >= 65 and no critical missing/security flags",
                "Potential Match": "48 <= match_score < 72",
                "Needs Review": "30 <= match_score < 48 OR >=3 missing fields OR security/readability flag",
                "Not Aligned": "match_score < 30",
            },
            "autonomous_decision": False,
        }

        return ClassificationResult(
            category=category,
            rationale=rationale,
            criteria_evaluated=criteria,
            recommended_draft_type=draft_type,
            requires_human_decision=True,
        )
