#!/usr/bin/env bash
# One-command setup for Ubuntu 22.04 / 24.04 laptops.
#
#   chmod +x setup-ubuntu.sh && ./setup-ubuntu.sh
#
# Installs Docker if needed, creates .env with fresh secrets, builds and starts the app,
# loads the sample data, and prints the URL and logins. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")"

say()  { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
ok()   { printf '\033[1;32m  ✓ %s\033[0m\n' "$*"; }
fail() { printf '\033[1;31m  ✗ %s\033[0m\n' "$*"; exit 1; }

# ---------------------------------------------------------------- 1. Docker
say "Checking Docker"
if ! command -v docker >/dev/null 2>&1; then
  echo "  Docker not found. Installing Docker Engine (needs your sudo password)..."
  sudo apt-get update -y
  sudo apt-get install -y ca-certificates curl
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER" || true
  ok "Docker installed"
fi
if ! docker compose version >/dev/null 2>&1 && ! sudo docker compose version >/dev/null 2>&1; then
  echo "  Installing the Docker Compose plugin..."
  sudo apt-get install -y docker-compose-plugin || sudo apt-get install -y docker-compose-v2
fi
sudo systemctl enable --now docker >/dev/null 2>&1 || true

# Use plain "docker" if this user can reach the daemon, otherwise sudo (first run after install).
if docker info >/dev/null 2>&1; then DOCKER="docker"; else DOCKER="sudo docker"; fi
$DOCKER info >/dev/null 2>&1 || fail "Docker is not running. Try: sudo systemctl start docker"
ok "Docker ready ($($DOCKER --version | cut -d, -f1))"

# ---------------------------------------------------------------- 2. .env + secrets
say "Preparing configuration"
command -v python3 >/dev/null 2>&1 || sudo apt-get install -y python3
if [ ! -f .env ]; then
  cp .env.example .env
  ok "Created .env"
fi
python3 scripts/make_secrets.py .env | sed 's/^/  /'

# Older versions of this project used a MinIO container, whose images were withdrawn from
# Docker Hub. Switch such .env files to the built-in encrypted file volume.
if grep -qE '^S3_ENDPOINT_URL=http://(localhost|minio):9000' .env; then
  sed -i -E 's#^STORAGE_BACKEND=.*#STORAGE_BACKEND=local#; s#^S3_ENDPOINT_URL=.*#S3_ENDPOINT_URL=#; s#^S3_ACCESS_KEY=dopminio$#S3_ACCESS_KEY=#; s#^S3_SECRET_KEY=dopminio-secret-123$#S3_SECRET_KEY=#' .env
  ok "Updated .env to store encrypted files in a Docker volume (MinIO no longer needed)"
fi
$DOCKER rm -f dop-minio-1 >/dev/null 2>&1 || true
# Older .env files pre-created admin@example.com with another password, clashing with the sample admin.
if grep -qE '^BOOTSTRAP_ADMIN_EMAIL=admin@example\.com' .env; then
  sed -i -E 's#^BOOTSTRAP_ADMIN_EMAIL=.*#BOOTSTRAP_ADMIN_EMAIL=#; s#^BOOTSTRAP_ADMIN_PASSWORD=.*#BOOTSTRAP_ADMIN_PASSWORD=#' .env
  ok "Cleared the old bootstrap admin from .env (the sample data has admin@example.com)"
fi

# Free ports check (8080 site, 8000 API, 5432 database)
LISTENING="$(ss -ltn 2>/dev/null | awk '{print $4}' || true)"
OURS="$($DOCKER compose ps --format '{{.Ports}}' 2>/dev/null || true)"
for port in 8080 8000 5432; do
  if grep -qE "[:.]${port}\$" <<<"$LISTENING"; then
    if ! grep -q ":${port}->" <<<"$OURS"; then
      echo "  ! Port ${port} is already used by another program."
      [ "$port" = 5432 ] && echo "    A local PostgreSQL is probably running. Stop it with: sudo systemctl stop postgresql"
      fail "Free port ${port} and run this script again."
    fi
  fi
done
ok "Ports 8080, 8000, 5432 are free"

# ---------------------------------------------------------------- 3. Build and start
say "Building and starting the app (first time takes 3-6 minutes)"
$DOCKER compose up -d --build

say "Waiting for the API to become healthy"
for i in $(seq 1 90); do
  if curl -fsS http://localhost:8000/api/readyz >/dev/null 2>&1; then ok "API is up"; break; fi
  [ "$i" = 90 ] && { $DOCKER compose logs --tail=50 api; fail "API did not start. Logs are above."; }
  sleep 2
done

# ---------------------------------------------------------------- 4. Sample data
say "Loading sample data"
$DOCKER compose --profile demo run --rm seed

# ---------------------------------------------------------------- 5. Done
cat <<'EOF'

  ┌───────────────────────────────────────────────────────────────────┐
  │  Website     http://localhost:8080                                │
  │  API docs    http://localhost:8000/api/docs                       │
  │                                                                   │
  │  Password for every sample account:  Demo12345!                   │
  │    owner@example.com    data owner (requests waiting for you)     │
  │    buyer@example.com    requester (has granted data to view)      │
  │    hiring@example.com   requester    lender@example.com           │
  │    both@example.com     owner and requester                       │
  │    admin@example.com    administrator                             │
  │                                                                   │
  │  Stop:          docker compose down                               │
  │  Start again:   docker compose up -d                              │
  │  Wipe all data: docker compose down -v                            │
  └───────────────────────────────────────────────────────────────────┘
EOF
if [ "$DOCKER" = "sudo docker" ]; then
  echo "  Note: log out and back in once so you can run docker without sudo."
fi
command -v xdg-open >/dev/null 2>&1 && xdg-open http://localhost:8080 >/dev/null 2>&1 || true
