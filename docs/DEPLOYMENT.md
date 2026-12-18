# Deployment

## Option A: one Linux server with Docker (pilot / demo)

Works on any VM (AWS EC2, Azure VM, GCP, DigitalOcean, Hetzner), 2 vCPU / 4 GB RAM is plenty for Phase 1.

```bash
# On the server (Ubuntu 22.04+)
curl -fsSL https://get.docker.com | sh
git clone https://github.com/<you>/<repo>.git dop && cd dop
cp .env.example .env
python3 scripts/make_secrets.py .env
nano .env        # set ENVIRONMENT=production, COOKIE_SECURE=true, strong POSTGRES_PASSWORD,
                 # S3 keys, BOOTSTRAP_ADMIN_*, CORS_ORIGINS=https://your-domain
docker compose up -d --build
```

### HTTPS

Put a TLS reverse proxy in front of the `web` container (port 8080). The simplest is **Caddy**, which gets certificates automatically:

```bash
sudo apt install -y caddy
sudo tee /etc/caddy/Caddyfile >/dev/null <<'EOF'
your-domain.com {
    encode zstd gzip
    reverse_proxy 127.0.0.1:8080
    header Strict-Transport-Security "max-age=63072000; includeSubDomains"
}
EOF
sudo systemctl reload caddy
```

Then set `WEB_PORT=127.0.0.1:8080` style binding (or a firewall) so only Caddy is public. Open ports 80 and 443 only.

### Backups

```bash
# Database (daily cron)
docker compose exec -T db pg_dump -U dop -Fc dop > backup-$(date +%F).dump
# Files: back up the vault-data volume (or, with S3, enable bucket versioning/replication)
```

**Back up `MASTER_KEY_B64` separately** (password manager or secret manager). Database backups are useless without it, and anyone with both can read the data, so never store them together.

## Option B: managed cloud (production)

Run the same two images (`backend/`, `frontend/`) on a container platform and replace the local services with managed ones:

| Local | Production |
|---|---|
| `db` container | Managed PostgreSQL 16 (RDS / Cloud SQL / Azure Flexible Server), automatic backups, PITR |
| `vault-data` volume | `STORAGE_BACKEND=s3`: AWS S3, GCS (S3 interop) or another S3-compatible store in the client's country; leave `S3_ENDPOINT_URL` empty for AWS |
| `MASTER_KEY_B64` | `KEY_STORE=aws_kms`, `AWS_KMS_KEY_ID=<key arn>`, IAM role with `kms:Encrypt` / `kms:Decrypt` only |
| `.env` file | Secret manager injected as environment variables |
| `migrate` service | One-off job / init task per release, before rolling the API |
| `api` replicas | 2+ instances behind a load balancer, autoscale on CPU / latency; `WEB_CONCURRENCY` workers each |
| `web` | Same nginx image, or upload `frontend/dist` to a CDN and route `/api` to the API |

### Scaling notes

* API is stateless; add replicas freely. Tune `DB_POOL_SIZE` × replicas × workers to stay under the database's connection limit, or add PgBouncer.
* Full-text search uses a GIN index; at very large scale move search to OpenSearch fed from `summaries` without changing the API contract.
* With KMS, each record read costs one KMS decrypt. For high read volumes add a short-lived in-memory DEK cache (the AWS Encryption SDK caching CMM is the standard approach).
* Rate limits live in nginx per instance; behind several web instances use the load balancer's or a WAF's rate limiting.

## Production checklist

- [ ] `ENVIRONMENT=production`, `COOKIE_SECURE=true`, HTTPS + HSTS
- [ ] New `JWT_SECRET`, new master key (or KMS), strong DB and S3 passwords
- [ ] `CORS_ORIGINS` set to the real domain only
- [ ] Database and bucket in the agreed hosting country; bucket not public; versioning on
- [ ] Backups tested by restoring; master key backed up separately
- [ ] Bootstrap admin password changed after first login, then `BOOTSTRAP_ADMIN_*` removed
- [ ] Logs shipped to your log platform; alerts on 5xx rate and `/api/readyz`
- [ ] Terms of use cover copying/photographing viewed data (SOW §7)
- [ ] Client's own legal advice on data protection in launch countries (SOW §10)
