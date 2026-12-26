# FLOOD application security

## Implemented controls

- The C++ executable is resolved from a server-controlled path. Requests cannot select an executable or working directory.
- The uploaded filename is used only as display metadata. Uploaded content is written to a random UUID directory with a fixed server-side filename.
- Only `.csv` upload names are accepted. CSV rows, dimensions, values, finiteness, elevation ranges, and total cell count are validated before execution. The C++ engine validates the DEM independently.
- Uploads are limited to 25 MiB. Requests with an excessive declared Content-Length are rejected.
- Simulation duration, time steps, time-series allocation, and total cell-step work are bounded before the engine starts.
- At most two simulations per application process may execute concurrently. Additional requests wait up to five seconds for a slot and then receive HTTP 429.
- Engine execution is stopped after the configured 180-second timeout.
- API-key comparison uses `secrets.compare_digest`. The key is supplied through environment configuration, never hardcoded.
- Artifact downloads use a fixed allowlist and a strictly validated random run identifier. Client-supplied artifact paths are never resolved against the filesystem.
- The dashboard does not persist the API key in browser storage.
- Security response headers include a restrictive Content Security Policy, frame denial, MIME sniffing protection, referrer policy, and a restrictive permissions policy.
- The Docker image runs as an unprivileged user with a read-only root filesystem, dropped Linux capabilities, no-new-privileges, bounded memory/CPU/process count, and a persistent data volume.

## Required deployment practices

1. Set a unique, high-entropy `FLOOD_API_KEY` for every deployed environment.
2. Keep the service bound to loopback or a private network. The supplied Compose file binds `127.0.0.1:8000` on the host.
3. Place an HTTPS reverse proxy or managed TLS load balancer in front of the service before remote access. Do not send API keys over plain HTTP on an untrusted network.
4. Configure the proxy to enforce a request-body limit no greater than the application upload limit plus multipart overhead, a connection/read timeout, and per-client request rate limits.
5. Keep the data volume private. Simulation inputs may contain sensitive site or infrastructure information.
6. Back up the persistent data volume, restrict backup access, and define a retention policy before production use.
7. Keep container base images and pinned Python dependencies updated through reviewed dependency changes.
8. Restrict access to Docker, the host, deployment secrets, logs, and the reverse-proxy configuration.

## Important limitations

- The built-in API key is a shared service credential, not user accounts, role-based access control, or per-user attribution.
- Rate limiting by client IP is expected to be enforced at the reverse proxy. The application itself limits active simulation processes and work per run.
- The application does not encrypt stored input DEMs or result files at rest. Use encrypted host storage or encrypted volumes when required by the data classification.
- The application does not claim compliance certification or independent security audit status.
- Do not expose the API directly to the public internet without TLS, authentication, perimeter rate limiting, monitoring, backups, and an operational security review.
