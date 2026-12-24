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

## 5. Connect Instagram (in the studio, no server edits)
Open **Settings → Integrations → Instagram** (`/settings/integrations/instagram`) and follow the 9 steps: create the Meta app,
paste the App ID, App Secret and Unified Login Configuration ID, validate, copy the redirect URI into Meta, connect your account, run **Test connection**.
The App Secret is encrypted with `APP_SECRET_KEY` and stored in Postgres; it is never shown again. Changes apply at once, with no redeploy.

`INSTAGRAM_APP_ID` / `INSTAGRAM_APP_SECRET` in `.env` still work. Credentials saved in the studio take precedence only when
both are saved there, and **Use server environment instead** switches back.

## 5b. Other API keys (optional)
```bash
nano /opt/time-machine-india/.env      # optional ANTHROPIC / OPENAI / ELEVENLABS keys
bash /opt/time-machine-india/deploy/hostinger/install.sh   # applies them (keeps data and secrets)
```

**Rotating `APP_SECRET_KEY`:** copy its current value into `APP_SECRET_KEY_PREVIOUS`, set a new `APP_SECRET_KEY`, and run
`update.sh`. On start-up the API re-encrypts every stored token and app secret under the new key. Then remove `APP_SECRET_KEY_PREVIOUS`.
Never change `APP_SECRET_KEY` without this step, or stored tokens and the app secret become unreadable.

## 6. Use your own domain (optional, any time)
1. Add a DNS **A record** for `studio.yourdomain.com` → the VPS IP.
2. Run `bash /opt/time-machine-india/deploy/hostinger/install.sh studio.yourdomain.com`. Caddy gets a certificate for the new name, and `.env` is updated.
3. In **Settings → Integrations → Instagram → step 5**, change the domain. The new redirect URI is generated for you.
   Register it in the Meta app (step 6) and reauthorize each account.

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
