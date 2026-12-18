# ApplyEase

An accessibility-first job application assistant (hackathon problem PS003). Find a job, understand it in plain language, and apply one question at a time with a screen reader, keyboard or voice.

**Stack:** React 19 + TypeScript + Vite (frontend) · FastAPI + SQLAlchemy (backend) · SQLite for local use, PostgreSQL for Docker/CI · optional Claude API for Job Lens.

## Quick start

You need Node 22+ and Python 3.11+. No database server is required.

```bash
# 1. API (creates tables and seeds the demo data on first start)
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt
cd backend && uvicorn app.main:app --reload --port 8000

# 2. Frontend (new terminal, repository root)
npm install
npm run dev                                             # http://localhost:5173
```

Sign in with the demo candidate: **asha.verma@example.com / ApplyEase123!** (the login page also has a "Use demo candidate" button).

**Docker instead:** `docker compose up --build`, then open http://localhost:5173 (API on :8000, PostgreSQL included).

**AI is optional.** Without `ANTHROPIC_API_KEY`, Job Lens shows the original posting and plain keyword extraction, and labels it as such. To enable real analysis, copy `backend/.env.example` to `backend/.env` and set the key.

## Commands

| Command | What it does |
|---|---|
| `npm run dev` / `npm run build` | Dev server / type-check + production build |
| `npm run test:unit` | Frontend logic tests (validation, drafts, voice grammar, uploads) |
| `npm run test:e2e` / `npm run test:a11y` | Playwright journeys / axe scan of every page. Needs `npx playwright install chromium`, the API running, and `TEST_RESET_TOKEN` set to the same value for the API and the tests |
| `npm run test:lighthouse` | Lighthouse CI on the public pages (accessibility must score 0.95 or higher) |
| `pip install -r backend/requirements-dev.txt && pytest -q backend/tests` | Backend tests (throwaway SQLite database) |
| `npm run assets` | Regenerate the 3D models and animations (`tools/`) |
| `npm run format` | Prettier over the project |

Manual testing with screen readers and disabled users is described in [docs/ACCESSIBILITY-TESTING.md](docs/ACCESSIBILITY-TESTING.md). It has no results yet.

## How it works

- **Job Lens** extracts responsibilities, requirements and process from a posting. Every AI claim must carry an exact source span; claims whose text is not in the posting, or that invent salary/deadline figures, are dropped. Results are cached per posting text.
- **Resume upload** accepts PDF, DOC and DOCX up to 5 MB. The server checks the extension, the file's first bytes and the size, stores it under a random name outside any web root, and only its owner can download or delete it. An application cannot be confirmed unless its resume is a file the applicant actually uploaded.
- **Jobs** come from the seeded demo set, jobs you import by pasting text (private to you), and, if enabled, a live feed. Search runs on the server with pagination ("Load more", no infinite scroll).
- **Apply Wizard** is driven by each job's question schema, autosaves to the browser and the server, and resumes at the saved step. Sensitive questions are never prefilled.
- **Submit** is two server steps: `/confirm` records deliberate confirmation (and re-validates every answer), then `/submit` creates the receipt. Editing after confirming requires confirming again; a submitted application cannot be edited.
- **Voice** is push-to-talk (hold the microphone, or hold Alt+V) with a fixed command grammar. Say **help** to hear it. If the browser is unsure what it heard, it asks "Did you say…?" and waits for yes or no (spoken or by button). Submitting by voice is never confirmed this way: it needs a clear "submit", a read-back, then a clear "confirm submit". Voice can be turned off with the "Voice commands" toggle.
- **Sessions** are per device. Signing in on a second device does not sign out the first. Refresh tokens rotate on every use; replaying an old one after a short grace period ends that device's session. The Settings page lists devices and can sign any of them out.
- **Support note** (Settings) is optional, off by default, stored encrypted, never used to rank or filter jobs, and not sent to any employer in this build.

### Running it for real

- **Migrations:** the API applies Alembic migrations on startup (`AUTO_MIGRATE=true`), and adopts older databases created before migrations existed. Change `backend/app/models.py` together with a new file in `backend/migrations/versions/`; `pytest` fails if they disagree. To run them by hand: `cd backend && alembic upgrade head`.
- **Probes:** `GET /health` says the process is up; `GET /ready` checks the database and the upload folder (and Redis if configured) and returns 503 if any fail. Every response carries an `X-Request-ID`, and each request logs one line (method, path, status, time; never bodies, query strings or tokens).
- **Several API processes:** set `REDIS_URL` (and `pip install -r backend/requirements-redis.txt`) so sign-in and AI rate limits are shared. If Redis is unreachable, limits fall back to per-process memory rather than blocking sign-in. Docker Compose does this for you.
- **Production:** set `ENVIRONMENT=production` with a unique `JWT_SECRET` (32+ characters) and a `DISCLOSURE_ENCRYPTION_KEY`; the server refuses to start without them.

### Deploying for free

Neon (database) + Render (API) + Vercel (frontend), all on free tiers: see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). `render.yaml` and `vercel.json` are included, and `python backend/scripts/smoke.py <api-url>` checks a live deployment. On free hosting the API sleeps when idle, so the first visit shows a "waking up" message for up to a minute; resumes are stored in the database because there is no persistent disk; and uploads, sign-ups and AI calls are capped.

### Optional: live job feed

Set `FEED_ENABLED=true` (see `backend/.env.example`). The server then pulls listings from [Arbeitnow](https://www.arbeitnow.com)'s public API at most once per `FEED_REFRESH_HOURS`, shows the source on every listing, and sends people to the listing's own page to apply. Check the provider's current terms before relying on it. It is **mostly Germany and Europe**, so for an India-focused deployment add a regional source in `backend/app/feeds.py`.

## Known limits

- **No real-world accessibility evidence yet.** The code is built for screen readers, keyboard and voice and passes automated checks, but nobody has tested it with NVDA, VoiceOver, TalkBack or disabled users. That is the biggest gap.
- Partner submit is a demo integration, not a live employer connection. External jobs use the Application Kit.
- The demo candidate's resume is a blank placeholder PDF.
- Job links are not fetched; paste the posting text instead. There is no employer posting form, because public posting needs moderation.
- Uploaded files are stored on local disk (a Docker volume in Compose) or, with `STORAGE_BACKEND=db`, in the database. There is no virus scanning and no cloud storage.
- Speech recognition depends on the browser (Chromium-based browsers work best) and sends audio to the browser vendor's service.
- The 3D models are simple generated shapes and the animations were written by hand and checked structurally, not hand-modelled or reviewed by a designer.
- Migrations and the job feed, throttling with Redis, and the session logic have tests, but the API tests have not been run against a real server in the environment this was built in.
- English only. No email or SMS notifications. No browser extension for external forms.

## What could come next

1. Run the manual protocol and fix what it finds.
2. A regional job source and an employer posting flow with moderation.
3. Hindi and Marathi interface text, reviewed by native speakers.
4. Email (and later SMS) notifications for status changes.
5. A browser extension that fills external employer forms from the wizard.
6. Virus scanning and cloud storage for uploads; automated backups.
