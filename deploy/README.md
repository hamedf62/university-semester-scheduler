# Shared-host deployment

Run from the repository root as the deployment owner. The existing host nginx should forward the entire domain (including `/api`) to `http://127.0.0.1:18640`. TLS and Cloudflare origin certificates are managed outside this stack.

On first deployment only, run `python3 deploy/init-runtime.py`. Back up the generated mode-0600 file and the database separately. Replacing the env file does not rotate credentials in an existing PostgreSQL volume. Do not use the project's `.env`, print expanded Compose config, or run `down -v` against the live stack.

```sh
ENV_FILE="$HOME/.config/semester-scheduler/runtime.env"
docker compose --env-file "$ENV_FILE" up -d --build --wait backend
sh deploy/rebuild-frontend.sh
docker compose --env-file "$ENV_FILE" ps
```

The backend runs `alembic upgrade head` before accepting traffic. A fresh installation has no application accounts. Account provisioning is a separate operator action; do not run demo seeds on this deployment. For subsequent frontend-only changes, run `sh deploy/rebuild-frontend.sh` after UI work is ready.
