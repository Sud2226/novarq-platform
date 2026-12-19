#!/usr/bin/env sh
# Creates .env from .env.example with random secrets. Never overwrites an existing .env.
set -e
cd "$(dirname "$0")/.."
if [ -f .env ]; then echo ".env already exists, leaving it alone"; exit 0; fi
rand() { head -c 64 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c "$1"; }
fernet=$(head -c 32 /dev/urandom | base64 | tr '+/' '-_')
sed -e "s|^SECRET_KEY=.*|SECRET_KEY=$(rand 48)|" \
    -e "s|^ENCRYPTION_KEY=.*|ENCRYPTION_KEY=$fernet|" \
    -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(rand 24)|" \
    -e "s|^S3_SECRET_KEY=.*|S3_SECRET_KEY=$(rand 32)|" .env.example > .env
chmod 600 .env
echo "Wrote .env with generated secrets. Back up ENCRYPTION_KEY separately: stored files and credentials cannot be decrypted without it."
