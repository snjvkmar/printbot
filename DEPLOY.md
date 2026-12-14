# Deploy on Cloudflare (Worker + container)
Run these yourself; nothing here is run for you. Needs the Workers Paid plan ($5/month), Node 20+ and Docker running.

1. Database: create a free Postgres at Neon or Supabase. Copy the URL and change the start to `postgresql+psycopg://`.
2. PDFs: in the Cloudflare dashboard create an R2 bucket (`hanna-pdfs`) and an R2 API token (Object Read & Write). Note the account id, access key id and secret.
3. `cd cloudflare && npm install && npx wrangler login`
4. Set each value with `npx wrangler secret put NAME` (it prompts, nothing goes in shell history):
   `ANTHROPIC_API_KEY`, `LLM_MODEL`, `DATABASE_URL`, `USER_HASH_SALT`, `ADMIN_USER`, `ADMIN_PASSWORD`,
   `STORAGE_BACKEND` = `s3`, `S3_BUCKET` = `hanna-pdfs`, `S3_ENDPOINT_URL` = `https://<account id>.r2.cloudflarestorage.com`,
   `S3_REGION` = `auto`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `REVIEW_MODE`, `PILOT_ALLOWLIST`,
   `CONTROLLER_NAME`, `CONTROLLER_EMAIL`, and the four `WHATSAPP_*` values.
5. `npx wrangler deploy` (first build and push is slow). The container runs `alembic upgrade head`, then the app.
6. Test on the `*.workers.dev` address it prints: `/healthz`, then the web chat.
7. Move the domain: in Zero Trust > Networks > Tunnels remove the `hanna.eriniklabs.no` public hostname, uncomment `routes` in `wrangler.jsonc`, run `npx wrangler deploy` again. The Access app and the `/webhooks/whatsapp` Bypass policy stay as they are. Then stop the tunnel on your Mac.
8. Keep `max_instances` at 1. The container can be restarted at any time; all state is in Postgres and R2.

To run locally instead: `docker compose up`.
