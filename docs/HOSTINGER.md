# Deploying on Hostinger (VPS)

Time Machine India needs Python, FFmpeg, Postgres and Redis running side by side, so it runs on a **Hostinger VPS (KVM)**. Shared, Cloud and web-app hosting plans can't run it.

**What you end up with:** `https://<your-server>/` → the studio, with automatic HTTPS. A Celery render worker, a separate publish worker and a scheduler run in Docker. Postgres is backed up nightly and the rendered reels weekly.

## 1. Buy the server (hPanel → VPS → Get VPS)
| Setting | Choose |
|---|---|
| Plan | **KVM 2** (2 vCPU, 8 GB RAM, 100 GB NVMe). A reel renders in about 1 minute. KVM 1 works but renders at about half the speed |
| Location | **Mumbai 2** (it can't be changed later without wiping the server) |
| OS | **Ubuntu 24.04 with Docker** |
| Backups | turn on the free weekly backups |

Note the server's **hostname** (something like `srv123456.hstgr.cloud`) and its **IP** from the VPS overview.

## 2. Firewall (hPanel → VPS → Security → Firewall)
Create a rule set that **accepts TCP 22 (SSH), 80 (HTTP) and 443 (HTTPS)**, then activate it. Add the SSH rule first: activating a set with no SSH rule locks you out.

## 3. Put the code on GitHub
Create a **private** repo (for example `time-machine-india`) and push this project to it. The server only ever needs read access.

## 4. Install (hPanel → VPS → Manage → Browser terminal)
Paste these blocks one at a time.

**a) A read-only deploy key for GitHub**
```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/github_deploy -C "time-machine-vps" && cat ~/.ssh/github_deploy.pub
```
Copy the line it prints. In GitHub, open the repo → **Settings → Deploy keys → Add deploy key**, paste it, and leave *Allow write access* **off**.

**b) Clone and install**
```bash
printf 'Host github.com\n  IdentityFile ~/.ssh/github_deploy\n  StrictHostKeyChecking accept-new\n' >> ~/.ssh/config
git clone git@github.com:<github-user>/time-machine-india.git /opt/time-machine-india
bash /opt/time-machine-india/deploy/hostinger/install.sh
```
The first build takes 5–10 minutes. At the end it prints:
- the studio address, `https://srvXXXXXX.hstgr.cloud`
- your **studio token**. Open the studio, paste the token once, and that browser stays unlocked.
- the **Instagram OAuth redirect URI** to register in your Meta app.

## 5. Add your keys
```bash
nano /opt/time-machine-india/.env      # fill INSTAGRAM_APP_ID / SECRET, optional ANTHROPIC / OPENAI / ELEVENLABS keys
bash /opt/time-machine-india/deploy/hostinger/install.sh   # applies them (keeps data and secrets)
```

## 6. Use your own domain (optional, any time)
1. Add a DNS **A record** for `studio.yourdomain.com` → the VPS IP.
2. Run `bash /opt/time-machine-india/deploy/hostinger/install.sh studio.yourdomain.com`. Caddy gets a certificate for the new name, and `.env` is updated.
3. In the Meta app, replace the OAuth redirect URI with `https://studio.yourdomain.com/api/instagram/callback`.

## Day-to-day
| Task | Command (in `/opt/time-machine-india`) |
|---|---|
| Deploy the latest code | `bash deploy/hostinger/update.sh` |
| Watch renders | `docker compose -f deploy/docker-compose.prod.yml logs -f worker` |
| Watch publishing | `docker compose -f deploy/docker-compose.prod.yml logs -f publisher` |
| Status | `docker compose -f deploy/docker-compose.prod.yml ps` |
| Run a backup now | `timemachine-backup` (files in `/var/backups/timemachine`) |
| Show the studio token again | `grep STUDIO_API_TOKEN .env` |

## Troubleshooting
- **The browser says the site is not secure, or nothing loads:** check that the hostname or domain resolves to the server (`getent hosts <name>`) and that ports 80 and 443 are open in the firewall. Then run `docker compose -f deploy/docker-compose.prod.yml logs caddy`.
- **"API did not become healthy":** the installer prints the API logs. Usually it's a typo in `.env`.
- **A reel stuck on "generating" after a restart:** the scheduler re-queues lost jobs after 10 minutes. It marks renders that were interrupted mid-way as *failed* after 45 minutes; re-run those from the studio.
- **Publishing fails with "No public media URL":** `PUBLIC_MEDIA_BASE_URL` in `.env` must be `https://<your-domain>/media`. The installer sets it.
