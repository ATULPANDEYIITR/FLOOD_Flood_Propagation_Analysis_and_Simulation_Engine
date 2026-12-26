# FLOOD deployment runbook

This runbook covers deployment of the self-hosted FLOOD Simulation Studio container. It does not configure a cloud account or publish the application to a public hosting provider.

## 1. Host prerequisites

- Docker Engine with the Docker Compose plugin.
- Linux host recommended for the supplied Compose hardening controls.
- At least 2 CPU cores and 2 GiB RAM for the host; the container is limited to 2 CPU cores and 1 GiB memory by default.
- A persistent volume with sufficient space for uploaded DEMs and simulation results.
- A DNS name and HTTPS reverse proxy for remote access.

## 2. Configure and start

Clone the repository, prepare the environment file, and create an API key:

```bash
git clone https://github.com/ATULPANDEYIITR/FLOOD_Flood_Propagation_Analysis_and_Simulation_Engine.git
cd FLOOD_Flood_Propagation_Analysis_and_Simulation_Engine
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Place the generated value in `.env` as `FLOOD_API_KEY`. Do not reuse a key from another application or environment.

Set `FLOOD_ALLOWED_HOSTS` to include your public DNS hostname when serving through a reverse proxy, for example `flood.example.com,localhost,127.0.0.1`. The default allowlist accepts local hostnames only.

For remote HTTPS access, also add the public hostname to `FLOOD_ALLOWED_HOSTS`, for example `FLOOD_ALLOWED_HOSTS=flood.example.com,localhost,127.0.0.1`. The default allowlist accepts only local hostnames.

Build and start:

```bash
docker compose build
docker compose up -d
docker compose ps
docker compose logs --tail=100 flood
```

Verify application health:

```bash
curl --fail http://127.0.0.1:8000/healthz
curl --fail -H "X-API-Key: YOUR_API_KEY" http://127.0.0.1:8000/api/v1/limits
```

The dashboard is available at `http://127.0.0.1:8000`. Enter the API key in the dashboard before submitting simulations.

## 3. Enable remote HTTPS access

The Compose service publishes only to host loopback. Keep that binding when the reverse proxy runs on the same host.

A sample Caddy configuration is included in `deploy/Caddyfile.example`. Install Caddy on the host, replace `flood.example.com` with a DNS name you control, and configure the proxy to listen on standard HTTPS ports. Caddy can obtain and renew certificates when DNS and inbound network access are configured correctly.

Do not expose port 8000 directly to the public internet. At the reverse proxy or managed load balancer, configure:

- HTTPS only, with HTTP redirected to HTTPS.
- Request-body size no greater than the application's 25 MiB upload limit plus multipart overhead.
- Request and upstream read timeouts compatible with the 180-second simulation timeout.
- Per-client rate limiting and connection limits.
- Access and error logging that does not record API keys.
- Firewall rules that allow public access only to the reverse proxy.

The built-in key is one shared service key. There are no user accounts, session logins, or role-based permissions.

## 4. Storage, backup and restore

The named Docker volume `flood-simulation-data` contains original uploaded DEMs, generated result files, and run manifests. It survives normal container recreation and `docker compose down`.

Create a backup:

```bash
mkdir -p backups
docker run --rm \
  -v flood-simulation-data:/data:ro \
  -v "$PWD/backups:/backup" \
  alpine:3.21 \
  tar -czf /backup/flood-data-$(date -u +%Y%m%dT%H%M%SZ).tar.gz -C /data .
```

Store backups in encrypted storage with access limited to authorised operators. The application does not encrypt files at rest.

Restore into the volume only while the application is stopped. Verify the archive before restoring and retain a separate copy of the current volume until the restore has been validated.

```bash
docker compose down
# Restore the selected verified archive into the existing named volume.
docker run --rm \
  -v flood-simulation-data:/data \
  -v "$PWD/backups:/backup:ro" \
  alpine:3.21 \
  sh -c 'tar -xzf /backup/SELECTED_BACKUP.tar.gz -C /data'
docker compose up -d
```

The `SELECTED_BACKUP.tar.gz` name is an operator-selected backup file, not a generated repository artifact.

Define a data-retention policy appropriate to the sensitivity and volume of DEM uploads. The application does not automatically delete old runs. Remove selected run directories only after confirming retention, backup and audit requirements.

## 5. Upgrade and rollback

Before upgrading:

1. Review the code and dependency changes.
2. Run the complete GitHub Actions workflow.
3. Back up the persistent data volume.
4. Record the current image tag and source commit.

Build and recreate without deleting the data volume:

```bash
docker compose build --pull
docker compose up -d --force-recreate
docker compose ps
curl --fail http://127.0.0.1:8000/healthz
```

For rollback, redeploy the previously reviewed source commit or image tag and keep the same persistent volume. Do not run `docker compose down -v` as part of normal upgrades or rollback.

## 6. Operations

Useful checks:

```bash
docker compose ps
docker compose logs --since=30m flood
docker stats flood-simulation-studio
curl --fail http://127.0.0.1:8000/healthz
```

A health response with HTTP 503 means the application process is up but the C++ engine binary could not be resolved. Rebuild the image and inspect container logs.

A 429 response means all in-process simulation slots are occupied for longer than the queue wait window. Reduce request concurrency or increase capacity only after re-evaluating memory and CPU budgets.

A 422 response indicates invalid input, a rejected workload, or an engine-level validation failure. It is not a hydrological validity assessment.

## 7. Deployment boundary

This setup provides a self-hosted single-container application with one Uvicorn worker and a persistent local volume. It is not a managed multi-region service, does not provide a database-backed user directory, and does not include external monitoring or automatic backups. Scaling to multiple replicas requires shared durable storage, coordinated concurrency limits, and an operational review. Keep the model's exploratory-use warning visible in every deployment.
