# Shared-host deployment

**Existing installation? Do not start the new stack yet.** The former Compose file used the directory or `-p` project name; this one declares `semester-scheduler`. Both call the volume `postgres_data`, but Docker normally resolves those to **different volumes**. A healthy backend with no users or projects can mean the wrong database, not a successful upgrade.

Run from the repository root as the deployment owner. Keep the old checkout, images, env and volume until cutover is accepted. Never use `down -v`, prune volumes, or attach two Postgres servers to the same data directory. Do not print expanded Compose config or source a legacy `.env` in the new shell.

## Before any `up`: identify the source and destination

```sh
docker compose ls -a
docker ps -a --filter label=com.docker.compose.service=db \
  --format '{{.ID}} {{.Names}} {{.Label "com.docker.compose.project"}}'
docker volume ls --filter label=com.docker.compose.volume=postgres_data
```

If an earlier install might exist but cannot be identified (including stopped containers, orphan volumes or an external DB), **stop and locate it**. Do not infer that an empty volume is a first install. Only a confirmed first install may skip the cutover below.

Prepare the new mode-0600 env file once with `python3 deploy/init-runtime.py`; back it up securely. Never replace an existing runtime file to rotate credentials. In a clean shell without exported Compose or scheduler overrides:

```sh
set -eu
umask 077
ENV_FILE="$HOME/.config/semester-scheduler/runtime.env"
new() { docker compose -p semester-scheduler -f docker-compose.yml --env-file "$ENV_FILE" "$@"; }
```

## Existing installation: logical cutover (PostgreSQL 15)

1. **Identify and quiesce.** Set `OLD_DB` to the confirmed old database container ID and `BACKUP` to a new private backup directory outside the checkout. Inspect just its data mount:

   ```sh
   docker inspect "$OLD_DB" --format '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Type}} {{.Name}} {{.Source}}{{end}}{{end}}'
   docker exec "$OLD_DB" sh -ec 'psql -X -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT current_database(), current_user, version()"'
   ```

   Record the actual source mount, DB and owner. If these differ from the application connection, use the confirmed **application database** and an authorized dump role instead. Disable incoming traffic and stop old backend/workers and all external writers using the **old** Compose file/project. Keep the old DB running for the dump. Record representative IDs and per-table counts; verify users/projects against the expected installation.

   ```sh
   mkdir -m 700 "$BACKUP"
   counts="SELECT 'users',count(*) FROM app_user UNION ALL SELECT 'projects',count(*) FROM project UNION ALL SELECT 'courses',count(*) FROM course UNION ALL SELECT 'sections',count(*) FROM section ORDER BY 1"
   docker exec "$OLD_DB" sh -ec 'exec psql -XAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$1"' sh "$counts" > "$BACKUP/source.counts"
   docker exec "$OLD_DB" sh -ec 'exec pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$BACKUP/source.dump"
   docker exec -i "$OLD_DB" pg_restore --list < "$BACKUP/source.dump" > "$BACKUP/contents"
   ```

   Back up the archive, configs and count/ID records off-host. Rehearse the restore, upgrade and checks below on an isolated copy before the maintenance window; take a **final** dump after writers stop. Do not copy files out of a running PG data directory.

2. **Create a separate destination.** The default destination here is `semester-scheduler_postgres_data`. Confirm it is distinct from the source and **does not already exist** (`docker volume ls`, `docker volume inspect`). If it exists, or old and new project names collide, stop: inventory and back it up before arranging a separate destination. Do not delete, rename or reuse it to make these commands work. Start the new DB only; no API, migrations, frontend or seeds yet.

   ```sh
   new up -d --wait db
   docker inspect "$(new ps -q db)" --format '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}'
   new exec -T db psql -X -U scheduler -d scheduler -c '\dt'
   ```

   Confirm the mount matches the **new** volume and there are no application tables. `deploy/init-role.sql` runs **only on an empty PG data directory**. The old cluster may have a different `POSTGRES_USER`, database name, password and object owners. Setting `POSTGRES_*` or `SCHEDULER_DB_PASSWORD` against it does not create the new login, rotate passwords, or transfer ownership. On the new cluster, `postgres` is the administrator and `scheduler` owns the new database; restore as the latter **without** old owners or grants. Do not restore cluster globals or give the application superuser rights.

   ```sh
   new exec -T db pg_restore --single-transaction --exit-on-error --no-owner --no-acl \
     -U scheduler -d scheduler < "$BACKUP/source.dump"
   new exec -T db psql -XAt -v ON_ERROR_STOP=1 -U scheduler -d scheduler -c "$counts" > "$BACKUP/restored.counts"
   diff -u "$BACKUP/source.counts" "$BACKUP/restored.counts"
   new exec -T db psql -X -U scheduler -d scheduler -c '\dt+' -c '\ds+' -c "SELECT to_regclass('public.alembic_version')"
   ```

   Verify counts, known IDs and ownership (tables/sequences should belong to `scheduler`). Stop on any mismatch, restore error or unexpected emptiness.

3. **Migrate the restored copy with the API stopped.** `new build backend` first. Pick **one** path:

   * Populated `alembic_version`: inspect `SELECT version_num FROM alembic_version` and confirm a known revision (`new run --rm --no-deps backend alembic history`). Then `new run --rm --no-deps backend alembic upgrade head`.
   * **No version table**, populated former `create_all` schema: `new run --rm --no-deps backend python -m app.cli.adopt_legacy`. For an offline SQLite copy, from `backend/` use the same Python module with an explicit `DATABASE_URL=sqlite+aiosqlite:////absolute/path/to/copy.db`. The command verifies the frozen legacy schema, stamps `e71b3c5d90af` and upgrades in one transaction. It is not a general schema repair tool.
   * Empty version table, unknown revision, partial/drifted schema or failed verification: **stop**. Retain the backup and diagnostics; reconcile on a disposable copy. Never stamp `head` or a guessed baseline to bypass a refusal.

4. **Accept before routing traffic.** Compare `new run --rm --no-deps backend alembic current` with `new run --rm --no-deps backend alembic heads`. Re-run the counts and ID checks, check term selections and converted room values, then start backend and frontend as below. Verify login with an existing account and open a known project through the new endpoint **before enabling writes**. Keep old writers stopped; do not run demo seeds.

   **Rollback:** before writes resume, stop the new stack (no volume removal), reinstate the old project with its recorded volume, old env and images, verify old counts, then return traffic. After new writes have been accepted, stop writers and back up both databases first; reconcile those writes before switching back. Switching volumes does not merge data.

## Confirmed first installation or accepted cutover

```sh
new up -d --build --wait backend
sh deploy/rebuild-frontend.sh
new ps
```

The backend runs `alembic upgrade head` before accepting traffic. A fresh installation has no accounts, and creating users through the API requires an existing administrator, so create the first super-admin from the image:

```sh
docker compose run --rm -e ADMIN_PASSWORD='choose-a-strong-password' backend \
  python -m app.cli.create_admin
```

`ADMIN_USERNAME` (default `admin`) and `ADMIN_DISPLAY_NAME` are optional. The command refuses to overwrite an existing username and the new account must change its password on first login. Do not pass the password as a command-line argument; the `-e` form keeps it out of the image and the Compose file.

Host nginx should forward the entire domain (including `/api`) to `http://127.0.0.1:18640`. TLS and Cloudflare origin certificates are managed outside this stack. For subsequent frontend-only changes use `sh deploy/rebuild-frontend.sh`.
