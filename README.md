# ApplyEase

**An accessibility-first job application assistant built for keyboard, screen-reader, and voice-first users.**

[![CI](https://github.com/sadaf355/ApplyEase/actions/workflows/ci.yml/badge.svg)](https://github.com/sadaf355/ApplyEase/actions/workflows/ci.yml)

- **Live Demo**: `<LIVE_URL>`
- **Demo Login**: `demo@applyease.app` / `demo1234` (or click **Try the demo** on the landing page)

---

## 1. The Problem

Online job application portals routinely block disabled candidates before their qualifications are ever read:

- **Mississippi State University study (blind screen-reader users)**: Found that blind job seekers using screen readers frequently encounter unlabeled form controls, inaccessible CAPTCHAs, and session timeouts that erase progress mid-application.
- **PEAT (Partnership on Employment & Accessible Technology) 2015 survey**: 46% of respondents with disabilities rated their last online job application experience as "difficult to impossible," with 9% unable to complete it at all and 24% requiring assistance.

ApplyEase replaces multi-tab, timeout-prone portals with a single, calm, WCAG 2.2 AA-oriented workflow where every step is saved automatically and every action works via keyboard, screen reader, or voice.

---

## 2. The Solution

### Core User Journey
1. **Find (`/jobs`)**: Server-side search and filtering across roles, locations, and remote/hybrid modes with live-region result announcements.
2. **Understand (`/jobs/:id`, Job Lens)**: AI-assisted breakdown of requirements, responsibilities, and process steps—strictly grounded in the posting text with expandable source quotes.
3. **Apply (`/apply/:id/:step`)**: Schema-driven multi-step wizard with per-question autosave, resume upload, and optional encrypted support note.
4. **Confirm (`/apply/:id/review` → `/apply/:id/confirm`)**: Explicit two-step review and confirmation before final submission, followed by a receipt (`/apply/:id/receipt`).
5. **Track (`/applications`)**: View drafts and submitted applications, or use `/application-kit/:id` for external postings.

### Three Input Modes
- **Keyboard**: Full tab order, skip links, focus management on route changes, and customizable shortcuts (`?` for help).
- **Screen Reader**: Semantic landmarks, live-region announcer (`Announcer.tsx`), error summaries (`ErrorSummary.tsx`), and explicit `h1` + `<title>` updates per route.
- **Voice**: Deterministic command grammar (`src/lib/voiceGrammar.ts`) + dictation support (`src/lib/VoiceContext.tsx`).

---

## 3. Design Decisions & Trade-offs (ADRs)

- **Grounded AI**: `backend/app/ai.py` requires Job Lens summaries to quote the source posting and drops unsupported claims.
- **Two-step Confirm & Submit**: Review (`/review`) and Confirm (`/confirm`) are separate routes so accidental Enter/voice commands cannot submit prematurely.
- **Voice Safety**: `voiceGrammar.ts` never confirms a submission from a low-confidence guess or ambiguous `"yes"`.
- **Per-device Sessions**: `backend/app/security.py` uses refresh-token rotation with reuse detection and per-device session listing in `/settings`.
- **Private Resume Storage**: `backend/app/storage.py` validates file signatures (magic bytes) and size, storing files either on disk or in `file_blobs` (`STORAGE_BACKEND=db`).
- **Encrypted Support Note**: Optional accommodation/support notes are encrypted at rest (`DISCLOSURE_ENCRYPTION_KEY`) and never used for ranking.
- **Schema-driven Wizard**: `src/lib/wizard.ts` renders questions dynamically per job schema rather than hardcoding a single form.

---

## 4. Architecture

### System Overview
```mermaid
flowchart LR
  U[User: Keyboard / Screen Reader / Voice] --> FE[React 19 + Vite SPA]
  FE -->|REST + Cookie/Bearer| API[FastAPI Backend]
  API --> DB[(PostgreSQL / SQLite)]
  API --> ST[Storage: Local / DB file_blobs]
  API --> AI[Job Lens Grounding Engine]
```

### Database ER Diagram
```mermaid
erDiagram
  users ||--o{ user_sessions : has
  users ||--o{ profiles : has
  users ||--o{ stored_files : uploads
  users ||--o{ applications : creates
  stored_files ||--o| file_blobs : stores
  jobs ||--o| job_analyses : analyzed_by
  jobs ||--o{ applications : receives
  applications ||--o{ answers : contains
  applications ||--o| disclosures : optional_note
  applications ||--o| submissions : produces
```

### Apply / Confirm / Submit Sequence
```mermaid
sequenceDiagram
  participant U as User
  participant W as Wizard (Application.tsx)
  participant API as FastAPI
  U->>W: Answer step & autosave
  W->>API: PUT /applications/{job_id}/answers
  U->>W: Review (/review) -> Confirm (/confirm)
  U->>API: POST /applications/{job_id}/submit
  API-->>U: Receipt + submission ID
```

### Sign-in & Token Refresh Sequence
```mermaid
sequenceDiagram
  participant FE as Frontend
  participant API as FastAPI (/auth)
  FE->>API: POST /auth/login
  API-->>FE: Access JWT + Refresh Cookie
  FE->>API: POST /auth/refresh
  API-->>FE: Rotated Refresh Cookie + New Access JWT
```

---

## 5. Tech Stack

| Layer | Choice | Reason |
| --- | --- | --- |
| Frontend | React 19 + TypeScript + Vite | Fast iteration, strict typing, modern hooks |
| Styling | Modular CSS (`tokens`, `base`, `components`, `pages`) | Zero runtime overhead, CSS custom properties for light/dark/high-contrast |
| Backend | FastAPI + SQLAlchemy 2.0 + Alembic | Typed OpenAPI endpoints, async support, reproducible migrations |
| Database | PostgreSQL (prod) / SQLite (local) | Reliable relational storage with `psycopg` 3 pooler compatibility |
| Testing | Node test runner, pytest, Playwright, axe-core | Full-stack unit, API, E2E, and WCAG 2.2 AA automation |

---

## 6. Accessibility

- **Target**: WCAG 2.2 AA across light, dark (`prefers-color-scheme` + `html[data-theme="dark"]`), and high-contrast (`html[data-contrast="true"]`) modes.
- **Built-in Controls**: `AccessibilityPanel` (`src/components/AccessibilityPanel.tsx`) supports text size, high contrast, reduced motion (`html[data-motion="true"]`), and spacious layout.
- **Contrast Audit**: `python tools/check_contrast.py` verifies all 22 light, dark, and high-contrast token pairs (>= 4.5:1 text, >= 3.0:1 UI).
- **Important Note**: Automated axe-core checks do **not** replace assistive technology testing. Real screen-reader testing (NVDA, VoiceOver, TalkBack) and user testing have **not** been completed yet.

<details>
<summary>Manual Accessibility Testing Protocol</summary>

1. **Keyboard-only pass**: Navigate `/`, `/jobs`, `/jobs/:id`, `/apply/:id/1..review..confirm..receipt`, and `/settings` using only `Tab`, `Shift+Tab`, `Enter`, `Space`, and `Escape`. Verify focus is never lost or trapped.
2. **Screen reader pass (NVDA / VoiceOver / TalkBack)**: Verify landmark navigation, `h1` announcement on route change, live-region announcements on search and save, and form error summaries.
3. **Zoom & Reflow**: Test at 320px viewport width and 200% browser zoom with zero horizontal overflow.

</details>

---

## 7. Security & Privacy

- **Sessions**: Refresh-token rotation with reuse detection (`backend/app/security.py`), per-device session listing and revocation.
- **Rate Limiting**: In-memory/Redis-backed throttling (`backend/app/throttle.py`) on auth and file uploads.
- **Upload Validation**: File extension, MIME/magic-byte signature, and size limits (`backend/app/storage.py`).
- **Encryption**: Optional support notes encrypted with `DISCLOSURE_ENCRYPTION_KEY`.
- **Demo Reset**: `/__admin__/reset-demo` requires `DEMO_RESET_TOKEN`.

---

## 8. API Overview

| Method | Path | Purpose | Auth |
| --- | --- | --- | --- |
| `GET` | `/health` | Health check | Public |
| `POST` | `/auth/signup` | Register user | Public |
| `POST` | `/auth/login` | Sign in | Public |
| `POST` | `/auth/demo` | Sign in as demo user | Public |
| `POST` | `/auth/refresh` | Rotate refresh token | Refresh cookie |
| `POST` | `/auth/logout` | Revoke current session | Bearer |
| `GET` | `/auth/sessions` | List active sessions | Bearer |
| `DELETE` | `/auth/sessions/{session_id}` | Revoke a session | Bearer |
| `GET` | `/me` | Current user + profile | Bearer |
| `PUT` | `/profile` | Update candidate profile | Bearer |
| `GET` | `/jobs` | List/search jobs | Public |
| `GET` | `/jobs/{job_id}` | Get job details | Public |
| `POST` | `/jobs/import` | Import external job posting | Bearer |
| `GET` | `/jobs/{job_id}/analysis` | Get grounded Job Lens analysis | Public |
| `POST` | `/files/resume` | Upload resume | Bearer |
| `GET` | `/files` | List uploaded files | Bearer |
| `GET` | `/files/{file_id}/download` | Download file | Bearer |
| `DELETE` | `/files/{file_id}` | Delete file | Bearer |
| `GET` | `/applications` | List user applications | Bearer |
| `PUT` | `/applications/{job_id}/answers` | Save wizard answers | Bearer |
| `POST` | `/applications/{job_id}/submit` | Submit application | Bearer |
| `POST` | `/__admin__/reset-demo` | Reset demo state | `X-Demo-Reset-Token` |
| `POST` | `/__test__/reset` | Reset test state (non-prod) | `X-Test-Reset-Token` |

---

## 9. Project Structure

```text
ApplyEase/
├── backend/
│   ├── app/              # FastAPI app, models, security, storage, AI grounding
│   ├── migrations/       # Alembic migrations (0001..0003)
│   ├── scripts/          # seed.py, reset.py, smoke.py
│   └── tests/            # pytest API, upload, throttle, migration tests
├── src/
│   ├── components/       # AppShell, AccessibilityPanel, VoiceControl, ErrorSummary
│   ├── lib/              # API client, contexts, voice grammar, wizard schema
│   ├── pages/            # Landing, Jobs, JobLens, Application, Review, Confirm, Receipt
│   └── styles/           # tokens.css, base.css, components.css, pages.css
├── tests/
│   ├── unit/             # Node unit tests (validation, drafts, voice grammar)
│   └── e2e/              # Playwright journey & axe-core accessibility tests
└── tools/                # check_contrast.py, make_lottie.py, make_models.py
```

---

## 10. Getting Started

### Local (SQLite)
```bash
npm install
pip install -r backend/requirements-dev.txt
cd backend && uvicorn app.main:app --reload
# In a second terminal:
npm run dev
```

### Docker Compose
```bash
docker compose up -d
```

### Environment Variables
| Variable | Default | Description |
| --- | --- | --- |
| `ENVIRONMENT` | `development` | `development` or `production` |
| `DATABASE_URL` | `sqlite:///./applyease.db` | PostgreSQL or SQLite URL |
| `JWT_SECRET` | dev secret | 32+ char secret required in production |
| `DISCLOSURE_ENCRYPTION_KEY` | dev key | Fernet key for support notes |
| `STORAGE_BACKEND` | `local` | `local` or `db` (`file_blobs`) |
| `DEMO_RESET_TOKEN` | `""` | Token for `/__admin__/reset-demo` |
| `TEST_RESET_TOKEN` | `""` | Token for `/__test__/reset` |
| `VITE_API_URL` | `http://127.0.0.1:8000` | Backend API URL for frontend |

---

## 11. Testing

```bash
npm run typecheck          # TypeScript check
npm run test:unit          # Frontend unit tests (28 tests)
pytest -q backend/tests    # Backend pytest suite (61 tests)
python tools/check_contrast.py  # WCAG contrast check for all color tokens
npm run test:e2e           # Playwright E2E journey
npm run test:a11y          # Playwright + axe-core WCAG 2.2 AA scans
```

---

## 12. Deployment (Free Tiers: Neon + Render + Vercel)

1. **Neon**: Create a PostgreSQL database and copy both the `-pooler` connection string (`DATABASE_URL`) and the direct non-pooler connection string (`DATABASE_URL_DIRECT`). `backend/app/db.py` sets `prepare_threshold=None` for `psycopg` 3.
2. **Render**:
   - **Python Version**: Set `PYTHON_VERSION=3.12.7` in Render Environment Variables (or keep `.python-version` at the repo root).
   - **Root Directory**: **Root Directory must be empty**, or change the commands:
     - With Root Directory **empty** (recommended, matches `render.yaml`):
       - Build: `pip install -r backend/requirements.txt`
       - Start: `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*"`
     - With Root Directory set to **`backend`**:
       - Build: `pip install -r requirements.txt`
       - Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*"`
   - **Environment Variables**: `ENVIRONMENT=production`, `STORAGE_BACKEND=db`, `JWT_SECRET` (32+ chars), `DISCLOSURE_ENCRYPTION_KEY`, `DEMO_RESET_TOKEN`, `CORS_ORIGINS` (`https://...` with no trailing slash).
3. **Preflight Check**: Run `python backend/scripts/preflight.py` (add `--connect` to test both Neon URLs).
4. **Vercel**: Deploy the Vite frontend with `VITE_API_URL` pointing to Render.
5. **Smoke Test**: `python backend/scripts/smoke.py <API_URL>`.

### Troubleshooting First-Start Errors
- **Missing secrets (`JWT_SECRET`, `DISCLOSURE_ENCRYPTION_KEY`, `DEMO_RESET_TOKEN`)**: In `ENVIRONMENT=production`, the app refuses to start without non-default secrets. Generate them in Render or with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
- **`DATABASE_URL` is not PostgreSQL**: Ensure `DATABASE_URL` starts with `postgresql://` (or `postgres://`) rather than `sqlite://`.
- **Wrong pooled/direct string**: `DATABASE_URL` should use the Neon `-pooler` host; `DATABASE_URL_DIRECT` (used for migrations) must use the non-pooler host.

---

## 13. Known Limitations & Roadmap

- Manual screen-reader testing (NVDA, VoiceOver, TalkBack) is pending.
- Live browser screenshots and Lighthouse CI require an environment where Rollup's native binary is not blocked by OS Application Control.

---

## 14. Author & License

**Author**: Shaikh Sadaf Noor (Personal Project)

*License: Pending confirmation of license type.*
