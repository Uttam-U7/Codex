# TalentLens — Resume Analysis Dashboard

A React dashboard with a FastAPI backend for an organization reviewing student resumes against an open role. It follows the supplied sketches with a candidate list, match and gap breakdown, a sequential analysis queue, candidate reports, and personalized interview or rejection emails.


## Run locally

Requires Node.js 20 or later. Start the backend services first (see below), then run the React app:

```sh
npm install
npm run dev
```

The React app connects to `http://localhost:8000`. Start the frontend, API, PostgreSQL, and Redis worker together with Docker Compose and open `http://localhost:5173`. Set `VITE_API_BASE_URL` to use another API address.

## Start the API, database, and worker

Requires Docker Desktop. From this project folder:

```sh
docker compose up --build
```

The first analysis downloads the local embedding model. It uses FastEmbed with ONNX instead of PyTorch, reducing the Python dependency install considerably; the selected BGE model is about 67 MB. Open `http://localhost:8000/docs` for interactive API documentation. Uploaded files, PostgreSQL data, Redis queue data, and the model cache live in Docker volumes.

For local development, set `POSTGRES_PASSWORD` in `.env` before starting Docker Compose. The app builds the local database URL with SQLAlchemy so punctuation in the password is escaped safely. To use an external PostgreSQL service such as Neon, set a complete `DATABASE_URL`; the local database container can then be left unused.

## Dashboard flow
hi hlo
hlo

- **Analyze all resumes** sends queued resumes to a Redis/RQ worker. The worker extracts text, creates FastEmbed vectors, compares resumes, role skills, and project sections, and stores its report in PostgreSQL with pgvector.
- **Add more candidates** uploads PDF and DOCX files to the API (10 MB maximum each).
- Select a candidate to view their match score, skill gaps, project summary, and report.
- Candidates scoring 85% or higher get an interview invitation with a required interview date. Candidates below 85% get a rejection message with project recommendations based on skills missing from the resume. The recipient is the first email address extracted from the resume.
- To send email, configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_FROM_EMAIL` in `.env`; port 587 uses STARTTLS by default. For implicit TLS on port 465, set `SMTP_USE_SSL=true` and `SMTP_USE_TLS=false`.
- Search, filter, and switch between all candidates, shortlisted candidates, and the queue.

## Scope

The dashboard starts empty and loads only persisted candidates from PostgreSQL. It does not add sample candidates or simulate resume analysis. Create a role and add resumes to begin. The email preview is shown before sending, and delivery uses the configured SMTP provider. Match percentages are explainable relevance estimates, not probabilities of hiring success, and should support human review rather than make hiring decisions.

The local compose setup uses one configured organization (`ORGANIZATION_ID`) and one active role, created from the Job Description form. Before a public or multi-organization deployment, add authentication and bind the organization ID to the verified user session, add database migrations and retention controls, configure private object storage and a production secret manager, and review the scoring method with hiring stakeholders.
