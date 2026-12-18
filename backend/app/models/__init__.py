"""SQLAlchemy ORM models package."""

from backend.app.models.job_description import JobDescriptionAnalysisRecord
from backend.app.models.resume import ResumeRecord

__all__ = ["ResumeRecord", "JobDescriptionAnalysisRecord"]
