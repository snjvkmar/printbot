# Deploy (Fly.io or Render)
Run these yourself; nothing here is run for you. Copy `.env.example` to `.env` and fill it in first.

1. Fly.io: `fly launch --no-deploy` (use the Dockerfile; internal port 8000).
2. Database: `fly postgres create`, then `fly postgres attach`. Set `DATABASE_URL` to the `postgresql+psycopg://` form.
3. PDFs: `fly volume create pdfs` and mount it at `/data/pdfs`, or set `STORAGE_BACKEND=s3` with the S3 variables.
4. Secrets: `fly secrets set ANTHROPIC_API_KEY=... LLM_MODEL=... USER_HASH_SALT=... ADMIN_USER=... ADMIN_PASSWORD=...` (plus the rest of `.env`).
5. `fly deploy`. The container runs `alembic upgrade head` and then the app. Check `/healthz`.
6. Render: create a Web Service from the Dockerfile, add a Postgres instance and a persistent disk, and set the same variables.
7. WhatsApp: set the callback URL to `https://<app>/webhooks/whatsapp` with your verify token.
8. Keep a single instance: the web chat outbox and clarifying state live in memory.
9. Pilot: set `REVIEW_MODE=on` and `PILOT_ALLOWLIST` before inviting parents.
