import logging
from datetime import datetime, timezone
from time import perf_counter
from uuid import UUID

from sqlalchemy import select

from .database import SessionLocal
from .embeddings import embed_many
from .models import Job, Resume
from .resume_parser import extract_project_text, extract_text, find_contact, find_skills

logger = logging.getLogger(__name__)


def cosine_percent_from_distance(distance: float) -> int:
    similarity = 1.0 - distance
    return max(0, min(100, round((similarity + 1) * 50)))


def analyze_resume(resume_id: str) -> None:
    started = perf_counter()
    db = SessionLocal()
    resume = None
    try:
        resume = db.scalar(select(Resume).where(Resume.id == UUID(resume_id)))
        if resume is None:
            return
        resume.status = "processing"
        resume.error_message = None
        db.commit()

        job = db.scalar(select(Job).where(Job.id == resume.job_id))
        if job is None or job.description_embedding is None:
            raise ValueError("Add a job description and save it before analyzing resumes.")

        text = extract_text(resume.stored_path)
        candidate_name, email = find_contact(text, resume.original_filename)
        project_text = extract_project_text(text)
        resume_vector, project_vector = embed_many([text, project_text])
        resume.resume_embedding = resume_vector
        resume.project_embedding = project_vector
        db.flush()
        semantic_distance, project_distance = db.execute(select(
            Resume.resume_embedding.cosine_distance(job.description_embedding),
            Resume.project_embedding.cosine_distance(job.description_embedding),
        ).where(Resume.id == resume.id)).one()
        resume_skills = find_skills(text)
        required_skills = find_skills(job.description)
        matched = sorted(resume_skills & required_skills)
        missing = sorted(required_skills - resume_skills)

        skills_score = round(100 * len(matched) / max(len(required_skills), 1)) if required_skills else cosine_percent_from_distance(semantic_distance)
        semantic_score = cosine_percent_from_distance(semantic_distance)
        project_score = cosine_percent_from_distance(project_distance)
        # This is an explainable relevance estimate, not a probability of hiring success.
        overall = round(semantic_score * 0.40 + skills_score * 0.35 + project_score * 0.25)

        resume.candidate_name = candidate_name
        resume.email = email
        resume.project_excerpt = project_text[:1200]
        resume.score = overall
        resume.skills_score = skills_score
        resume.projects_score = project_score
        resume.role_relevance_score = semantic_score
        resume.matched_skills = matched
        resume.missing_skills = missing
        resume.summary = (
            f"Resume and project content show {semantic_score}% semantic alignment with the role. "
            f"{len(matched)} of {len(required_skills)} identified role skills were found in the resume. "
            "Review the cited resume evidence before making a hiring decision."
        )
        resume.status = "completed"
        resume.analyzed_at = datetime.now(timezone.utc)
        db.commit()
        logger.info("Analyzed resume %s in %.2f seconds", resume.original_filename, perf_counter() - started)
    except Exception as exc:
        db.rollback()
        if resume is not None:
            resume = db.scalar(select(Resume).where(Resume.id == UUID(resume_id)))
            if resume is not None:
                resume.status = "failed"
                resume.error_message = str(exc)[:500]
                db.commit()
        logger.exception("Resume analysis %s failed after %.2f seconds", resume_id, perf_counter() - started)
        raise
    finally:
        db.close()
