import re
from pathlib import Path

from docx import Document
from pypdf import PdfReader

SKILLS = [
    "Python", "Java", "JavaScript", "TypeScript", "React", "Angular", "Vue", "Node.js", "FastAPI",
    "Django", "Flask", "PostgreSQL", "SQL", "MongoDB", "Redis", "AWS", "Azure", "GCP", "Docker",
    "Kubernetes", "Git", "Linux", "Machine Learning", "Deep Learning", "NLP", "TensorFlow", "PyTorch",
    "Pandas", "NumPy", "REST API", "GraphQL", "HTML", "CSS", "Figma", "CI/CD", "GitHub Actions",
]


def extract_text(path: str) -> str:
    file = Path(path)
    if file.suffix.lower() == ".pdf":
        reader = PdfReader(str(file))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    elif file.suffix.lower() == ".docx":
        doc = Document(str(file))
        text = "\n".join(paragraph.text for paragraph in doc.paragraphs)
        for table in doc.tables:
            text += "\n" + "\n".join(" | ".join(cell.text for cell in row.cells) for row in table.rows)
    else:
        raise ValueError("Only PDF and DOCX resumes are supported.")
    if len(text.strip()) < 40:
        raise ValueError("We could not read enough text from this file. Try an exported PDF or DOCX.")
    return text[:100_000]


def find_contact(text: str, filename: str) -> tuple[str, str | None]:
    email_match = re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", text, re.I)
    lines = [re.sub(r"\s+", " ", line).strip(" •|-") for line in text.splitlines()]
    candidate = next((line for line in lines[:8] if 2 <= len(line.split()) <= 5 and len(line) < 65 and not re.search(r"@|https?://|resume|curriculum|\d{3}", line, re.I)), None)
    if not candidate:
        candidate = Path(filename).stem.replace("_", " ").replace("-", " ").title()
    return candidate[:180], email_match.group(0) if email_match else None


def find_skills(text: str) -> set[str]:
    folded = text.casefold()
    found: set[str] = set()
    for skill in SKILLS:
        escaped = re.escape(skill.casefold())
        if re.search(rf"(?<![\w+#.]){escaped}(?![\w+#.])", folded):
            found.add(skill)
    return found


def extract_project_text(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    project_words = re.compile(r"\b(projects?|selected work|portfolio|capstone)\b", re.I)
    start = next((i for i, line in enumerate(lines) if project_words.search(line)), None)
    if start is None:
        return text[:3000]
    section = []
    stop = re.compile(r"\b(education|experience|certifications|publications|awards)\b", re.I)
    for line in lines[start + 1:]:
        if stop.search(line) and len(section) > 1:
            break
        section.append(line)
        if sum(map(len, section)) > 3500:
            break
    return "\n".join(section)[:4000] or text[:3000]
