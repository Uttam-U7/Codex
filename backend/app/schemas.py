from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class JobOut(BaseModel):
    id: UUID
    title: str
    department: str
    location: str
    description: str
    threshold: int

    model_config = ConfigDict(from_attributes=True)


class JobUpdate(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    department: str = Field(default="Engineering", max_length=120)
    location: str = Field(default="Remote", max_length=180)
    description: str = Field(min_length=20, max_length=20_000)
    threshold: int = Field(default=85, ge=50, le=100)


class ResumeOut(BaseModel):
    id: UUID
    name: str
    role: str
    school: str | None
    file: str
    score: int | None
    skills_score: int | None
    projects_score: int | None
    role_relevance_score: int | None
    matched_skills: list[str]
    missing_skills: list[str]
    status: str
    email: str | None
    summary: str | None
    project_excerpt: str | None
    error_message: str | None
    analyzed_at: datetime | None
    created_at: datetime
    email_sent_at: datetime | None
    email_action: str | None


class AnalyzeOut(BaseModel):
    queued: int
    message: str


class EmailDraftRequest(BaseModel):
    interview_date: date | None = None


class EmailBatchRequest(BaseModel):
    resume_ids: list[UUID] = Field(min_length=1, max_length=500)
    interview_date: date | None = None
