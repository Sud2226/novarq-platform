#!/usr/bin/env bash
# One-command setup for a fresh Ubuntu server (AWS Lightsail / EC2, Azure VM, etc.).
#   sudo bash deploy/setup.sh
# Safe to run again: it keeps your passwords and data, pulls nothing by itself,
# and just rebuilds and restarts the app. To update the code first: git pull.
set -euo pipefail

cd "$(dirname "$0")"
DEPLOY_DIR="$(pwd)"
ENV_FILE="$DEPLOY_DIR/.env"
COMPOSE=(docker compose -f "$DEPLOY_DIR/docker-compose.prod.yml" --env-file "$ENV_FILE")

say() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }

if [ "$(id -u)" -ne 0 ]; then
  echo "Please run with sudo:  sudo bash deploy/setup.sh"; exit 1
fi

# 1. Docker
if ! command -v docker >/dev/null 2>&1; then
  say "Installing Docker (takes about a minute)"
  curl -fsSL https://get.docker.com | sh
fi
systemctl enable --now docker >/dev/null 2>&1 || true
if [ -n "${SUDO_USER:-}" ]; then usermod -aG docker "$SUDO_USER" || true; fi

# 2. Swap, so small servers (1-2 GB RAM) can build the web app
if [ "$(swapon --noheadings | wc -l)" -eq 0 ]; then
  mem_mb=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)
  if [ "$mem_mb" -lt 4000 ]; then
    say "Adding 2 GB of swap space (server has ${mem_mb} MB RAM)"
    fallocate -l 2G /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=2048
    chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
    grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  fi
fi

# 3. Settings file with random secrets (only created once)
public_ip() {
  local tok ip=""
  tok=$(curl -s -m 2 -X PUT http://169.254.169.254/latest/api/token \
        -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' || true)
  if [ -n "$tok" ]; then
    ip=$(curl -s -m 2 -H "X-aws-ec2-metadata-token: $tok" \
         http://169.254.169.254/latest/meta-data/public-ipv4 || true)
  fi
  if ! [[ "$ip" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    ip=$(curl -s -m 5 https://checkip.amazonaws.com | tr -d '[:space:]' || true)
  fi
  echo "$ip"
}
rand() { tr -dc 'A-Za-z0-9' </dev/urandom | head -c "$1"; }

if [ ! -f "$ENV_FILE" ]; then
  say "Creating settings file deploy/.env"
  ip=$(public_ip)
  if [ -z "$ip" ]; then echo "Could not find this server's public IP address."; exit 1; fi
  domain="${DOMAIN:-${ip//./-}.sslip.io}"
  sed -e "s|^DOMAIN=.*|DOMAIN=${domain}|" \
      -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(rand 32)|" \
      -e "s|^APP_DB_PASSWORD=.*|APP_DB_PASSWORD=$(rand 32)|" \
      -e "s|^JWT_SECRET=.*|JWT_SECRET=$(rand 64)|" \
      -e "s|^ANTHROPIC_API_KEY=.*|ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY:-}|" \
      "$DEPLOY_DIR/.env.example" > "$ENV_FILE"
  chmod 600 "$ENV_FILE"
fi
DOMAIN=$(grep '^DOMAIN=' "$ENV_FILE" | cut -d= -f2-)

# 4. Build and start
say "Building and starting LeadPilot AI (first time takes 5-10 minutes)"
"${COMPOSE[@]}" up -d --build --remove-orphans

say "Waiting for the app to come up"
for _ in $(seq 1 90); do
  if curl -fsS -m 5 "https://${DOMAIN}/api/health" >/dev/null 2>&1; then
    ai=$(curl -fsS -m 5 "https://${DOMAIN}/api/health" | sed -n 's/.*"ai_provider":"\([a-z]*\)".*/\1/p')
    cat <<MSG

  LeadPilot AI is live:  https://${DOMAIN}

  Demo logins (password demo1234):
    owner@demo.leadpilot.app   manager@demo.leadpilot.app   rep@demo.leadpilot.app

  AI copilot mode: ${ai:-unknown}  (mock = free Demo mode; add ANTHROPIC_API_KEY to deploy/.env for real AI)

MSG
    exit 0
  fi
  sleep 5
done

echo "The app did not answer on https://${DOMAIN} yet."
echo "Check: is port 443 (HTTPS) open in the server's firewall/networking tab?"
echo "Logs:  sudo docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env logs --tail=50"
exit 1
