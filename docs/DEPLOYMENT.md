# Deploying for free: Neon + Render + Vercel

Everything below fits the free tiers. Expect two limits: the API sleeps after about 15 idle minutes (the first request then
takes up to a minute, and the site tells visitors why), and the database is small (about 1 GB), so the app caps uploads and
sign-ups. Free Render services have no persistent disk, so resumes are kept in the database (`STORAGE_BACKEND=db`).

Do the steps in this order. You need a GitHub repository containing this project.

## 1. Neon (database)

1. Create a project in the region closest to where you will run Render.
2. Open **Connect**. Copy two connection strings: the **pooled** one (the host contains `-pooler`) and the **direct** one
   (switch off "Connection pooling").
3. Keep both. Do not edit the scheme: the app converts `postgresql://` to the right driver itself.

## 2. Render (API)

1. **New, Blueprint**, pick the repository. Render reads `render.yaml`.
2. When asked, paste: `DATABASE_URL` = the pooled string, `DATABASE_URL_DIRECT` = the direct string, `CORS_ORIGINS` = a placeholder such as
   `https://example.com` for now. The secrets (`JWT_SECRET`, `DISCLOSURE_ENCRYPTION_KEY`, `DEMO_RESET_TOKEN`) are generated for you.
3. After the first deploy, open the service logs. You should see the migrations run and the demo data seed.
4. Visit `https://<your-service>.onrender.com/health` (should say `{"ok":true,...}`) and then `/ready` (database `ok`).
5. Optional: add `ANTHROPIC_API_KEY` to turn on AI summaries. `AI_DAILY_LIMIT` caps daily calls. Without a key, Job Lens
   shows the original posting, which is fine for a demo.
6. Optional: add `CORS_ORIGIN_REGEX` such as `https://applyease(-[a-z0-9-]+)?\.vercel\.app` so Vercel preview deployments can reach the API.

## 3. Vercel (frontend)

1. **Add New, Project**, import the same repository. Vercel detects Vite; `vercel.json` already sets the build and the rewrite
   that makes deep links like `/jobs/acme-data` work.
2. Add environment variables: `VITE_API_URL` = your Render address (no trailing slash), and `VITE_SITE_URL` = your Vercel address
   (used for the social preview image). Variables are baked in at build time, so redeploy after changing them.
3. Deploy, then copy the production address.

## 4. Connect them

1. In Render, set `CORS_ORIGINS` to the exact Vercel address (no trailing slash). Render redeploys.
2. Open the Vercel site. The first load may show "Waking up the server" for up to a minute. Then use **Try the demo**.

## 5. Keep the demo tidy (GitHub Actions, free)

Add two repository secrets: `API_URL` (the Render address) and `DEMO_RESET_TOKEN` (copy the generated value from Render's
environment page). The workflow `.github/workflows/demo-reset.yml` then runs daily, wipes what visitors did as the demo
candidate and deletes accounts older than 30 days, which keeps the free database small. Run it once by hand from the
Actions tab to check it works.

## 6. Check it

```bash
python backend/scripts/smoke.py https://<your-service>.onrender.com
```

Then run the browser tests against the live site (see the README) and Lighthouse on the Vercel address.

## Limits to know about

| Service | Limit | What the app does about it |
|---|---|---|
| Render free | Sleeps when idle; up to a minute to wake; 750 instance hours a month; no persistent disk | Warm-up request on page load, a "waking up" message, patient retries for reads, resumes stored in the database |
| Neon free | About 1 GB; pauses when idle and resumes in a fraction of a second | Small connection pool that recycles, `/health` does not touch the database, upload and sign-up caps, old accounts purged |
| Vercel Hobby | Free for personal, non-commercial use | Static site only; fine for a portfolio |

Pinging the API all day to keep it awake uses almost all of Render's 750 hours for a single service, so only do it while
you are actively applying for jobs. Check each provider's current limits before relying on them.

## Troubleshooting

- **The site loads but sign-in fails with a network error:** `CORS_ORIGINS` does not exactly match the Vercel address, or
  `VITE_API_URL` was set after the build. Fix and redeploy.
- **Render deploy fails on startup with a secret or database error:** production mode refuses to start without a unique
  `JWT_SECRET` (32+ characters), a `DISCLOSURE_ENCRYPTION_KEY`, and a PostgreSQL `DATABASE_URL`.
- **Migrations hang or fail on Neon:** make sure `DATABASE_URL_DIRECT` is the direct (non-pooled) string.
- **Resumes disappear:** check `STORAGE_BACKEND=db` is set on Render.
- **Everything is slow once:** that is the cold start. Reload after a minute.
