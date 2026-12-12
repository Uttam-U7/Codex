import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .analysis import analyze_resume
from .config import settings
from .database import SessionLocal, get_db, initialize_database
from .embeddings import embed
from .email_service import build_email_draft, send_email
from .models import Job, Resume
from .queue import analysis_queue
from .schemas import AnalyzeOut, EmailDraftRequest, JobOut, JobUpdate, ResumeOut

DEFAULT_DESCRIPTION = (
    "We’re looking for a curious Software Engineer to join our product team. "
    "You will build reliable web applications with React, TypeScript, Python, and PostgreSQL. "
    "You enjoy collaborating across design and engineering, and care about writing clean, maintainable code. "
    "Experience with AWS and modern CI/CD is a plus."
)
ALLOWED_EXTENSIONS = {".pdf", ".docx"}

app = FastAPI(title="TalentLens Resume Analysis API", version="1.0.0", description="Resume intake, role matching, and queued candidate analysis.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.on_event("startup")
def startup() -> None:
    initialize_database()
    with SessionLocal() as db:
        job = db.scalar(select(Job).where(Job.organization_id == settings.organization_id, Job.title == "Software Engineer"))
        if job is None:
            db.add(Job(
                organization_id=settings.organization_id,
                title="Software Engineer",
                department="Engineering",
                location="San Francisco, CA",
                description=DEFAULT_DESCRIPTION,
                threshold=settings.match_threshold,
            ))
            db.commit()


def current_job(db: Session) -> Job:
    job = db.scalar(select(Job).where(Job.organization_id == settings.organization_id).order_by(Job.created_at).limit(1))
    if job is None:
        raise HTTPException(status_code=404, detail="No job description is configured.")
    return job


def to_resume_out(resume: Resume) -> ResumeOut:
    return ResumeOut(
        id=resume.id,
        name=resume.candidate_name,
        role=resume.job.title,
        school=resume.school or "Resume uploaded",
        file=resume.original_filename,
        score=resume.score,
        skills_score=resume.skills_score,
        projects_score=resume.projects_score,
        role_relevance_score=resume.role_relevance_score,
        matched_skills=resume.matched_skills or [],
        missing_skills=resume.missing_skills or [],
        status=resume.status,
        email=resume.email,
        summary=resume.summary,
        project_excerpt=resume.project_excerpt,
        error_message=resume.error_message,
        analyzed_at=resume.analyzed_at,
        created_at=resume.created_at,
    )

@app.get("/")
def root():
    return {"message":"This is the backend for AI resume analyzer"}

@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(select(func.now()))
    analysis_queue.count
    return {"status": "ok", "database": "connected", "queue": "connected"}


@app.get("/api/jobs/current", response_model=JobOut)
def read_current_job(db: Session = Depends(get_db)) -> Job:
    return current_job(db)


@app.put("/api/jobs/current", response_model=JobOut)
def update_current_job(payload: JobUpdate, db: Session = Depends(get_db)) -> Job:
    job = current_job(db)
    job.title = payload.title.strip()
    job.department = payload.department.strip()
    job.location = payload.location.strip()
    job.description = payload.description.strip()
    job.threshold = payload.threshold
    job.description_embedding = embed(job.description)
    db.commit()
    db.refresh(job)
    return job


@app.get("/api/candidates", response_model=list[ResumeOut])
def list_candidates(db: Session = Depends(get_db)) -> list[ResumeOut]:
    job = current_job(db)
    resumes = db.scalars(
        select(Resume).where(
            Resume.organization_id == settings.organization_id,
            Resume.job_id == job.id,
        ).order_by(Resume.created_at.desc())
    ).all()
    return [to_resume_out(resume) for resume in resumes]


@app.post("/api/resumes", response_model=list[ResumeOut], status_code=201)
async def upload_resumes(files: list[UploadFile] = File(...), db: Session = Depends(get_db)) -> list[ResumeOut]:
    if not files:
        raise HTTPException(status_code=400, detail="Choose at least one PDF or DOCX resume.")
    job = current_job(db)
    upload_root = Path(settings.upload_dir).resolve()
    upload_root.mkdir(parents=True, exist_ok=True)
    created: list[Resume] = []
    max_bytes = settings.max_upload_mb * 1024 * 1024

    try:
        for upload in files:
            original = Path(upload.filename or "resume").name
            extension = Path(original).suffix.lower()
            if extension not in ALLOWED_EXTENSIONS:
                raise HTTPException(status_code=415, detail=f"{original}: only PDF and DOCX files are supported.")

            resume_id = uuid.uuid4()
            target = upload_root / f"{resume_id}{extension}"
            size = 0
            try:
                with target.open("wb") as output:
                    while chunk := await upload.read(1024 * 1024):
                        size += len(chunk)
                        if size > max_bytes:
                            raise HTTPException(status_code=413, detail=f"{original}: maximum file size is {settings.max_upload_mb} MB.")
                        output.write(chunk)
            except Exception:
                target.unlink(missing_ok=True)
                raise
            finally:
                await upload.close()

            if size == 0:
                target.unlink(missing_ok=True)
                raise HTTPException(status_code=400, detail=f"{original}: the file is empty.")

            resume = Resume(
                id=resume_id,
                organization_id=settings.organization_id,
                job_id=job.id,
                original_filename=original[:255],
                stored_path=str(target),
                status="queued",
            )
            db.add(resume)
            created.append(resume)
        db.commit()
        for resume in created:
            db.refresh(resume)
        return [to_resume_out(resume) for resume in created]
    except Exception:
        db.rollback()
        for resume in created:
            Path(resume.stored_path).unlink(missing_ok=True)
        raise


@app.post("/api/jobs/current/analyze", response_model=AnalyzeOut)
def analyze_all(db: Session = Depends(get_db)) -> AnalyzeOut:
    job = current_job(db)
    if not job.description.strip():
        raise HTTPException(status_code=400, detail="Save a job description before starting analysis.")
    if job.description_embedding is None:
        # Embed once on demand for the seeded role, then reuse for each candidate.
        job.description_embedding = embed(job.description)
        db.commit()

    resumes = db.scalars(select(Resume).where(
        Resume.organization_id == settings.organization_id,
        Resume.job_id == job.id,
        Resume.status.in_(["queued", "failed"]),
    ).order_by(Resume.created_at.asc())).all()
    for resume in resumes:
        resume.status = "queued"
        resume.error_message = None
    db.commit()

    for resume in resumes:
        analysis_queue.enqueue(analyze_resume, str(resume.id), job_id=f"resume-{resume.id}-{uuid.uuid4().hex[:8]}", result_ttl=3600, failure_ttl=86400)
    return AnalyzeOut(queued=len(resumes), message=f"Queued {len(resumes)} resume(s) for sequential analysis.")


@app.get("/api/queue")
def queue_status(db: Session = Depends(get_db)):
    job = current_job(db)
    counts = dict(db.query(Resume.status, func.count(Resume.id)).filter(
        Resume.organization_id == settings.organization_id,
        Resume.job_id == job.id,
    ).group_by(Resume.status).all())
    return {
        "queued": counts.get("queued", 0),
        "processing": counts.get("processing", 0),
        "completed": counts.get("completed", 0),
        "failed": counts.get("failed", 0),
        "total": sum(counts.values()),
        "worker_queue_depth": analysis_queue.count,
    }


@app.get("/api/candidates/{resume_id}/report")
def candidate_report(resume_id: uuid.UUID, db: Session = Depends(get_db)):
    resume = db.scalar(select(Resume).where(
        Resume.id == resume_id,
        Resume.organization_id == settings.organization_id,
    ))
    if resume is None:
        raise HTTPException(status_code=404, detail="Candidate not found.")
    if resume.status != "completed":
        raise HTTPException(status_code=409, detail="The analysis is not complete yet.")
    return {
        "candidate": to_resume_out(resume),
        "job": {"title": resume.job.title, "description": resume.job.description, "threshold": resume.job.threshold},
        "evidence": {
            "project_excerpt": resume.project_excerpt,
            "matched_skills": resume.matched_skills or [],
            "missing_skills": resume.missing_skills or [],
        },
        "scoring_method": "40% resume semantic similarity, 35% listed role skill coverage, 25% project section semantic similarity.",
        "review_note": "This is a relevance estimate, not a probability of hiring success. Review resume evidence and apply consistent human judgment.",
    }


@app.post("/api/candidates/{resume_id}/email-draft")
def candidate_email_draft(resume_id: uuid.UUID, payload: EmailDraftRequest, db: Session = Depends(get_db)):
    resume = db.scalar(select(Resume).where(
        Resume.id == resume_id,
        Resume.organization_id == settings.organization_id,
    ))
    if resume is None:
        raise HTTPException(status_code=404, detail="Candidate not found.")
    try:
        draft = build_email_draft(resume, payload.interview_date)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {**draft, "email_configured": settings.smtp_configured}


@app.post("/api/candidates/{resume_id}/send-email")
def send_candidate_email(resume_id: uuid.UUID, payload: EmailDraftRequest, db: Session = Depends(get_db)):
    resume = db.scalar(select(Resume).where(
        Resume.id == resume_id,
        Resume.organization_id == settings.organization_id,
    ))
    if resume is None:
        raise HTTPException(status_code=404, detail="Candidate not found.")
    if not settings.smtp_configured:
        raise HTTPException(status_code=503, detail="Email delivery is not configured. Add SMTP settings to the environment.")
    try:
        draft = build_email_draft(resume, payload.interview_date)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if draft["action"] == "interview" and payload.interview_date is None:
        raise HTTPException(status_code=422, detail="Select an interview date before sending the invitation.")
    try:
        send_email(draft["to"], draft["subject"], draft["body"])
    except Exception as exc:
        raise HTTPException(status_code=502, detail="The email provider could not send the message. Check SMTP settings and server logs.") from exc
    return {"status": "sent", "to": draft["to"], "action": draft["action"], "message": "Email sent successfully."}


@app.delete("/api/candidates/{resume_id}", status_code=204)
def delete_candidate(resume_id: uuid.UUID, db: Session = Depends(get_db)) -> None:
    resume = db.scalar(select(Resume).where(
        Resume.id == resume_id,
        Resume.organization_id == settings.organization_id,
    ))
    if resume is None:
        raise HTTPException(status_code=404, detail="Candidate not found.")
    stored_path = resume.stored_path
    db.delete(resume)
    db.commit()
    Path(stored_path).unlink(missing_ok=True)
