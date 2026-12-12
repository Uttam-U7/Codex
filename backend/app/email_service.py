from datetime import date
from email.message import EmailMessage
import smtplib
import ssl

from .config import settings
from .resume_parser import find_skills

EMAIL_THRESHOLD = 85

PROJECT_IDEAS = {
    "python": "Build a REST API with authentication, PostgreSQL storage, and automated tests.",
    "fastapi": "Build a FastAPI service with validation, PostgreSQL persistence, and API documentation.",
    "django": "Build a full-stack Django app with user accounts, permissions, and a tested REST API.",
    "flask": "Build a small Flask service with a database-backed API and automated tests.",
    "javascript": "Build an interactive browser app that consumes a public API and handles loading and error states.",
    "typescript": "Build a typed task management app with reusable components and form validation.",
    "react": "Build a responsive React dashboard with reusable components, search, and accessible forms.",
    "angular": "Build an Angular dashboard with typed services, routing, and unit tests.",
    "vue": "Build a Vue application with reusable components, routing, and API integration.",
    "node.js": "Build a Node.js API with authentication, input validation, and automated tests.",
    "postgresql": "Design a PostgreSQL schema for a small product, then add indexes, constraints, and useful reports.",
    "sql": "Create a data analysis project with a normalized schema, complex SQL queries, and a dashboard.",
    "mongodb": "Build a document-backed API and demonstrate schema validation and aggregation queries.",
    "redis": "Add Redis caching and a background job queue to a small web application.",
    "aws": "Deploy a containerized application to AWS and document its monitoring and security settings.",
    "azure": "Deploy a containerized application to Azure and document its monitoring and security settings.",
    "gcp": "Deploy a containerized application to Google Cloud and document its monitoring and security settings.",
    "docker": "Containerize a full-stack application with Docker Compose and document its service health checks.",
    "kubernetes": "Deploy a small service to Kubernetes with health probes, resource limits, and a rolling update.",
    "machine learning": "Build a reproducible machine-learning project with a clear dataset, evaluation, and model card.",
    "deep learning": "Create a small deep-learning experiment with a documented dataset, baseline, and evaluation.",
    "nlp": "Build a text classification or semantic search project and explain its evaluation and limitations.",
    "tensorflow": "Train and evaluate a small TensorFlow model, then package a simple prediction interface.",
    "pytorch": "Train and evaluate a PyTorch model with a reproducible data pipeline and experiment notes.",
    "pandas": "Analyze a public dataset with a clean pandas notebook and a concise findings report.",
    "numpy": "Implement and compare a small numerical algorithm with NumPy and a clear benchmark.",
    "rest api": "Build and document a REST API with pagination, validation, authentication, and tests.",
    "graphql": "Build a GraphQL API with typed schemas, authorization, and a small client app.",
    "html": "Create a semantic, accessible portfolio site with responsive layouts.",
    "css": "Create a responsive interface and document its accessibility and cross-screen behavior.",
    "figma": "Create a Figma prototype for a real user workflow and document design decisions and usability feedback.",
    "ci/cd": "Set up a CI/CD pipeline that runs tests, builds a container, and deploys to a staging environment.",
    "github actions": "Create a GitHub Actions workflow for linting, tests, container builds, and release artifacts.",
    "git": "Collaborate on a small open-source project using focused pull requests and clear commit history.",
    "linux": "Package and operate a small Linux service with logs, configuration, and a deployment guide.",
}

def project_recommendations(missing_skills: list[str]) -> list[str]:
    ideas = []
    for skill in missing_skills:
        idea = PROJECT_IDEAS.get(skill.casefold())
        if idea and idea not in ideas:
            ideas.append(idea)
        if len(ideas) == 3:
            break
    if not ideas:
        ideas = [
            "Build and document a small end-to-end project that solves a real problem related to this role.",
            "Add automated tests, a clear README, and a short explanation of your technical decisions.",
            "Deploy the project and include screenshots, a live demo, and the source code in your portfolio.",
        ]
    return ideas

def role_recommendations(resume_text: str, current_role: str) -> list[str]:
    skills = {skill.casefold() for skill in find_skills(resume_text or "")}
    role_groups = [
        ("Frontend Developer", {"react", "angular", "vue", "typescript", "javascript", "html", "css"}),
        ("Backend / API Developer", {"python", "java", "node.js", "fastapi", "django", "flask", "rest api", "graphql"}),
        ("Data Analyst / SQL Developer", {"sql", "postgresql", "mongodb", "pandas", "numpy"}),
        ("Cloud / DevOps Engineer", {"aws", "azure", "gcp", "docker", "kubernetes", "linux", "ci/cd", "github actions"}),
        ("Machine Learning / NLP Engineer", {"machine learning", "deep learning", "nlp", "tensorflow", "pytorch"}),
        ("UI/UX or Product Designer", {"figma"}),
    ]
    suggestions = []
    for label, relevant_skills in role_groups:
        evidence = sorted(skill for skill in skills & relevant_skills)
        if evidence:
            suggestions.append(f"{label} (your resume lists {', '.join(evidence[:4])})")
        if len(suggestions) == 3:
            break
    if not suggestions:
        suggestions = [
            f"Entry-level {current_role} roles with structured mentoring",
            "Junior software developer roles where you can demonstrate your strongest coursework or portfolio work",
            "QA / software testing roles that value careful problem solving and documented project work",
        ]
    return suggestions


def build_email_draft(resume, interview_date: date | None = None) -> dict:
    if resume.status != "completed" or resume.score is None:
        raise ValueError("Analyze this resume before preparing an email.")
    if not resume.email:
        raise ValueError("No email address was found in this resume.")

    candidate = resume.candidate_name or "there"
    role = resume.job.title
    if resume.score >= EMAIL_THRESHOLD:
        date_text = interview_date.strftime("%A, %B %d, %Y").replace(" 0", " ") if interview_date else "the date we agree on"
        subject = f"Interview invitation: {role}"
        body = (
            f"Hi {candidate},\n\n"
            f"Your resume has been reviewed and verified for the {role} position. "
            f"We would like to invite you to an interview on {date_text}.\n\n"
            "Please reply to confirm your availability. We look forward to speaking with you.\n\n"
            "Best,\nTalent Acquisition Team"
        )
        return {"action": "interview", "to": resume.email, "subject": subject, "body": body, "projects": []}

    projects = project_recommendations(resume.missing_skills or [])
    roles = role_recommendations(resume.extracted_text or "", role)
    subject = f"Update on your application: {role}"
    role_list = "\n".join(f"- {suggestion}" for suggestion in roles)
    project_list = "\n".join(f"{index}. {idea}" for index, idea in enumerate(projects, 1))
    body = (
        f"Hi {candidate},\n\n"
        f"Thank you for applying for the {role} position. After reviewing your resume, "
        "we have decided not to move forward with your application at this time.\n\n"
        "Based on the skills listed in your resume, you may also want to explore these role types:\n\n"
        f"{role_list}\n\n"
        f"If you would like to apply to our company again for a {role} role in the future, "
        "these projects could help strengthen your portfolio and demonstrate the skills we look for:\n\n"
        f"{project_list}\n\n"
        "We wish you the best with your continued learning and future applications.\n\n"
        "Best,\nTeam Codex."
    )
    return {"action": "rejection", "to": resume.email, "subject": subject, "body": body, "roles": roles, "projects": projects}

def send_email(recipient: str, subject: str, body: str) -> None:
    if not settings.smtp_host or not settings.smtp_from_email:
        raise RuntimeError("Email delivery is not configured. Set SMTP_HOST and SMTP_FROM_EMAIL.")

    message = EmailMessage()
    message["From"] = settings.smtp_from_email
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    context = ssl.create_default_context()
    if settings.smtp_use_ssl:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=20, context=context) as client:
            if settings.smtp_username:
                client.login(settings.smtp_username, settings.smtp_password)
            client.send_message(message)
        return

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as client:
        client.ehlo()
        if settings.smtp_use_tls:
            client.starttls(context=context)
            client.ehlo()
        if settings.smtp_username:
            client.login(settings.smtp_username, settings.smtp_password)
        client.send_message(message)
