# Put LeadPilot AI online for a demo (AWS Lightsail)

You get a public HTTPS link like `https://13-233-5-7.sslip.io` that anyone can open.
Everything runs on one small server. Time needed: about 20 minutes.
Cost: the 2 GB Lightsail server is about US$12 a month (check the
[Lightsail pricing page](https://aws.amazon.com/lightsail/pricing/) for current prices and any free months for new accounts).
Delete the server when the demo is over and billing stops.

The Anthropic API key is **optional**. Without it the AI copilot runs in free "Demo mode"
with the same approvals and audit log.

## 1. Create the server

1. Sign in at <https://lightsail.aws.amazon.com> (create an AWS account first if you don't have one).
2. Click **Create instance**.
3. **Region**: pick **Mumbai (ap-south-1)** or whatever is closest to your audience.
4. **Platform**: Linux/Unix. **Blueprint**: click **OS Only**, then **Ubuntu 24.04 LTS**.
5. **Plan**: pick the one with **2 GB** memory (smaller plans are too small to build the app).
6. Name it `leadpilot` and click **Create instance**. Wait until it says **Running**.

## 2. Open the HTTPS door and fix the address

1. Click the instance name, then the **Networking** tab.
2. Under **IPv4 Firewall**, click **Add rule**, choose **HTTPS**, and **Create**.
   (SSH and HTTP are already there. Keep them.)
3. On the same tab, click **Attach static IP**, give it a name, and attach it.
   This keeps the server's address the same if it restarts. It is free while attached.

## 3. Let the server download the code (repo is private)

1. Open <https://github.com/settings/personal-access-tokens/new>.
2. Name: `leadpilot-server`. Expiration: 30 days. **Repository access**: *Only select repositories* → `leadpilot-ai`.
3. **Permissions** → Repository permissions → **Contents: Read-only**. Click **Generate token** and copy it.
   Keep this token to yourself. You will paste it only into the server window in the next step.

## 4. Install and start the app

1. Back in Lightsail, on the instance page click **Connect using SSH**. A black terminal window opens in your browser.
2. Paste these two lines and press Enter. When it asks, type your GitHub username, and paste the token as the password (nothing shows while you paste; that's normal):

   ```bash
   git clone https://github.com/Sud2226/leadpilot-ai.git
   cd leadpilot-ai && sudo bash deploy/setup.sh
   ```

3. Wait 5–10 minutes. At the end it prints your link, for example:

   ```
   LeadPilot AI is live:  https://13-233-5-7.sslip.io
   ```

4. Open it and sign in with `owner@demo.leadpilot.app` / `demo1234`
   (also `manager@…` and `rep@…`), or click **Create a workspace**.

## Optional: turn on real Claude AI

In the SSH window:

```bash
cd ~/leadpilot-ai && sudo nano deploy/.env
```

Paste your key after `ANTHROPIC_API_KEY=`, press Ctrl+O, Enter, Ctrl+X, then run `sudo bash deploy/setup.sh` again.

## Everyday commands (in the SSH window, inside `~/leadpilot-ai`)

| To… | Run |
|---|---|
| Get the latest code and restart | `git pull && sudo bash deploy/setup.sh` |
| See logs | `sudo docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env logs --tail=100` |
| Stop the app | `sudo docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env down` |
| Wipe all data and start fresh | add `-v` to the stop command, then run setup again |

## Your own domain (optional)

At your domain provider, add an **A record** (e.g. `crm.yourcompany.com`) pointing to the static IP.
Then change `DOMAIN=` in `deploy/.env` to that name and run `sudo bash deploy/setup.sh` again.
HTTPS is set up automatically.

## Mobile app

Start Expo with `EXPO_PUBLIC_API_URL=https://<your-domain>` and the phone app talks to the hosted server.

## If something goes wrong

- **Link doesn't open**: check step 2 (the HTTPS rule) and wait a minute; the certificate is issued on first visit.
- **Setup stopped with "Killed"**: the plan is too small. Use the 2 GB plan or bigger.
- **Azure or EC2 instead**: any Ubuntu VM works. Open ports 22, 80 and 443 and run the same two commands.

## What's in this folder

- `docker-compose.prod.yml`: database, Redis, API, worker, web app and Caddy. Only Caddy (ports 80/443) faces the internet; it gets the HTTPS certificate and sends `/api/*` to the API and everything else to the web app.
- `Caddyfile`: the HTTPS and routing rules.
- `.env.example`: the settings template. `setup.sh` copies it to `deploy/.env` with random passwords.
- `setup.sh`: installs Docker, adds swap on small servers, writes `deploy/.env` once, builds and starts everything, and prints the link.
