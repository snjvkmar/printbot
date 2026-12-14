# Deploy on AWS Lightsail (one server, docker compose)
Run these yourself; nothing here is run for you. About $5-10/month. Keeps your existing Cloudflare tunnel, domain and Access rules.

1. Lightsail > Create instance: Linux, Ubuntu 24.04, region Stockholm (eu-north-1) or Frankfurt, plan 2 GB RAM (WeasyPrint needs memory). Networking: leave only SSH (22) open. No port 80/443 needed.
2. Connect (browser SSH button) and install Docker: `curl -fsSL https://get.docker.com | sh`, then `sudo usermod -aG docker $USER` and reconnect.
3. Get the code: `git clone https://github.com/snjvkmar/printbot && cd printbot` (use a deploy key or token if the repo is private).
4. Create `.env` on the server: `cp .env.example .env`, then edit with `nano .env`. Fill the app values (never paste them into chat), and add
   `POSTGRES_PASSWORD=` (long random) and `TUNNEL_TOKEN=` (Zero Trust > Networks > Tunnels > your tunnel > Configure > the token in the docker command).
   Set `DATABASE_URL` and `STORAGE_*` to anything; the compose file overrides them.
5. Start: `docker compose -f docker-compose.prod.yml up -d --build`. Migrations run on start. Check `docker compose -f docker-compose.prod.yml logs -f app`.
6. Move the tunnel: stop the one on your Mac (`sudo cloudflared service uninstall`). The public hostname `hanna.eriniklabs.no` -> `http://127.0.0.1:8000` stays as it is; the server's connector now serves it. Test `https://hanna.eriniklabs.no/healthz`.
7. Backups: Lightsail > the instance > Snapshots > enable automatic snapshots (covers Postgres and PDFs). Update later with `git pull && docker compose -f docker-compose.prod.yml up -d --build`.
