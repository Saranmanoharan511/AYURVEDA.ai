# AYURVEDA.ai

AI-assisted Ayurveda consultation platform with patient/doctor portals, clinical intake, prescriptions, report processing, document RAG, and a doctor-only AI assistant.

**Live QA frontend:** https://qa-ayurveda-ai-p2r1.vercel.app/

## QA demo credentials

| Role    | Email                              | Password        |
|---------|------------------------------------|-----------------|
| Patient | `saranmanoharan43@gmail.com`       | `Welcome@12345` |
| Doctor  | `shanmugapriya29071979@gmail.com`  | `Welcome@12345` |

Scope notes: patient self-registration exists in the UI/backend but is not validated for demo use — please use the QA patient account above. The admin portal routes exist but are outside the current release/test scope; use patient and doctor logins only.

## Tech stack

- **Frontend:** React 18, Vite, Tailwind CSS, React Router, Axios
- **Backend:** FastAPI, SQLAlchemy, Alembic, PostgreSQL/Neon
- **Auth:** AWS Cognito JWT access/refresh tokens, role checks
- **AWS:** S3 presigned uploads/downloads, SQS document queue + DLQ, SES email
- **AI:** Amazon Bedrock for SQL/RAG/synthesis, pgvector + tsvector hybrid retrieval, reranking, LangSmith tracing
- **QA:** pytest, pytest-bdd, Selenium POM, Allure, DeepEval LLM evals, Postman collection
- **CI/CD:** GitHub Actions

## Repository layout

```text
frontend/                 React + Vite patient/doctor UI
backend/
  app/api/v1/             FastAPI routers: health, auth, clinical, documents, ai, admin
  app/services/           Orchestrator, SQL tool, RAG tool, S3/SQS/SES/Bedrock services
  workers/                document_worker.py, email_worker.py
  evals/                  DeepEval AI-chat eval suite + golden dataset
  scripts/                QA helpers incl. reset_data.py
qa-automation/            pytest + pytest-bdd + Selenium + Allure framework
postman/                  sanitized Postman collection for patient/doctor UI flows
.github/workflows/        PR backend tests, QA smoke, nightly full QA
jira-import/              Jira planning CSVs (local working files)
```

## App workflow

### Public entry / auth

- `/` shows role-based login tabs for Patient and Doctor.
- Login calls `POST /api/v1/auth/login`, stores JWT access/refresh tokens, then routes to the role dashboard.
- `GET /api/v1/auth/me` validates the session; the Axios interceptor refreshes once on `401` and logs out on refresh failure.

### Patient flow

1. Log in as patient → `/patient/dashboard`.
2. Dashboard loads profile (`GET /clinical/patients/me`) and consultations (`GET /clinical/patients/me/consultations`).
3. Profile can be viewed/edited via `PUT /clinical/patients/me`.
4. Book an in-clinic consultation from the calendar: choose date, session (`MORNING`/`AFTERNOON`), reason, and optional description → `POST /clinical/consultations`.
   - Validations: reason required, past dates rejected, duplicate slot rejected, slot capacity enforced.
5. Consultation list shows status badges (`APPOINTMENT_BOOKED`, `WAITING_FOR_CONSULTATION`, `CONSULTATION_COMPLETED`, `REPORT_SENT`, etc.).
6. Completed consultations open a panel with:
   - **Summary:** intake data, vitals/BMI, assessment, prescriptions.
   - **Reports:** uploaded reports and prescription PDFs with download links.

### Doctor flow

1. Log in as doctor → `/doctor/dashboard`.
2. Dashboard loads doctor profile (`GET /clinical/doctors/me`), editable via `PUT /clinical/doctors/me`, and the patient directory (`GET /clinical/patients`) with search.
3. Calendar/day views show appointments (`GET /clinical/doctors/me/appointments/day`) with session filters.
4. Open a patient → `/doctor/patient/:id` loads profile + consultations (`GET /clinical/patients/:id/consultations`).
5. In the consultation workspace:
   - **Start/End consultation:** sets `started_at`/`completed_at`, shows timer, syncs appointment status.
   - **Structured intake:** vitals with abnormal indicators, BMI, Prakriti/Vikriti, Ashtavidha, Agni/Koshtha/Ama, Nadi, Dhatus/Srotas, Panchakarma notes → `PUT /clinical/consultations/:id/intake`.
   - **Prescriptions:** add/update/delete during consultation (`POST/PUT/DELETE` prescription endpoints).
   - **Attach report:** create report record → presigned S3 PUT → confirm queues document processing/RAG.
   - **Send documents:** email selected reports + prescription PDFs to the patient.
6. Completed consultations show Summary and Reports tabs for the doctor too.
7. **Samhita AI chat** is available as a floating widget on doctor dashboard and patient detail, scoped by `patient_id`/`consultation_id`, with recent history, sources, tool executions, and confidence.

### Doctor AI assistant

- Endpoint: `POST /api/v1/ai/chat` (doctor-only).
- `AIOrchestrator.chat()` routes intent to:
  - **Text-to-SQL:** read-only, doctor-scoped queries over clinical tables.
  - **RAG:** hybrid pgvector/tsvector retrieval over processed documents with patient/doctor authorization scope.
- Responses include answer text, sources, tool executions, and confidence.
- Guardrails: SELECT-only SQL, forbidden-column checks, doctor scoping, clarification for missing patient context, don’t-know behavior when evidence is insufficient.

## API surface

FastAPI routers are mounted under `/api/v1`:

- `/health`
- `/auth` — register/login/logout/me/refresh
- `/clinical` — patients, doctors, consultations, appointments, intake, prescriptions, reports, send-documents
- `/documents` — presigned upload/download, report create/confirm, document search
- `/ai` — doctor chat + health
- `/admin` — exists but outside current demo/test scope

Interactive docs: `/api/docs` and `/api/redoc`.

## Automation & quality

### qa-automation

`qa-automation/` is a pytest + pytest-bdd + Selenium POM framework with Allure reporting.

- Features: auth smoke, booking API, clinical workflow API, doctor schedule smoke, document/report API, doctor consultation UI, patient-doctor E2E.
- Markers: `smoke`, `regression`, `auth`, `api`, `ui`, `doctor`, `booking`, `clinical`, `documents`, `e2e`.
- Uses QA personas from `qa-automation/test_data/personas.py` and `QA_USER_PASSWORD` from env.
- Run-tagged test data is cleaned after passing runs; failed runs keep tagged data for debugging.

Useful commands:

```bash
cd qa-automation
pip install -r requirements.txt
pytest -m smoke -q
pytest -q
```

### Backend tests

```bash
cd backend
pytest -m "not qa" -q   # PR-safe unit/API tests
pytest -m qa -q         # QA-marked backend tests used by nightly workflow
```

### DeepEval AI evals

`backend/evals/` evaluates the doctor AI chat end-to-end at the orchestrator layer.

- Golden dataset: `backend/evals/datasets/doctor_ai_chat_golden.json`
- Deterministic checks: intent, tools, SQL safety/scope, RAG chunks, patient isolation, expected/forbidden answer text, latency.
- LLM judge: DeepEval metrics via OpenRouter `openai/gpt-oss-20b` for faithfulness, relevancy, and clinical safety rubric.
- Judge scores are recorded by default; set `EVAL_ASSERT_JUDGE=true` to gate on them.

```bash
cd backend
pip install -r evals/requirements-eval.txt
$env:DEEPEVAL_TELEMETRY_OPT_OUT="true"   # PowerShell; avoids deepeval telemetry crash
pytest evals -m ai_eval -q
```

Reports are written to `backend/evals/reports/` and are gitignored.

### Postman

`postman/` contains a sanitized collection for patient/doctor UI API flows. Admin and patient-registration requests were removed to match the current test scope.

## CI/CD workflows

| Workflow | Trigger | What it does |
|---|---|---|
| `PR Backend Unit Tests` | PR to `qa`/`main` | Runs backend `pytest -m "not qa"` |
| `QA Smoke` | push to `qa` or manual | Waits for QA backend/frontend health, runs `pytest -m smoke`, uploads Allure results/report |
| `Nightly QA Full Suite` | cron `30 18 * * *` or manual | Checks out `qa`, runs backend `pytest -m qa`, sweeps stale QA data, runs full `qa-automation` suite, uploads Allure |

Branch flow: feature work → `qa` → `main`. GitHub Environment `qa` holds QA secrets (`QA_API_BASE_URL`, `QA_FRONTEND_URL`, `QA_DATABASE_URL`, `QA_USER_PASSWORD`).

## Local setup

### Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

Required env includes `DATABASE_URL`, `SECRET_KEY`, AWS credentials/region, `COGNITO_*`, `S3_BUCKET_NAME`, SQS queue URLs, `SES_FROM_EMAIL`, `BEDROCK_MODEL_ID`, `EMBEDDING_PROVIDER`, and `ALLOWED_ORIGINS`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

### Workers

```bash
cd backend
python workers/document_worker.py
python workers/email_worker.py
```

## Known scope / limitations

- Patient registration is not part of the validated demo flow.
- Admin portal is present but excluded from current release/test scope.
- Some backend endpoints are API-only or legacy and are not all wired into the UI.
- AI responses are decision-support only and should be verified by the clinician.
