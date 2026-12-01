# Production deployment

The production stack is in `compose.prod.yml`. It keeps PostgreSQL, Redis, and MinIO data in Docker volumes, publishes only the web app and API ports, runs the frontend from Next.js standalone output, and builds the backend dependencies in a separate stage.

## First server setup

Install Docker Engine with the Compose plugin on `109.235.65.91`. Create `/opt/life-controller/.env` on the server before the first deployment. Do not commit this file. Set at least:

```dotenv
POSTGRES_DB=life_controller
POSTGRES_USER=life_controller
POSTGRES_PASSWORD=<strong random value>
DATABASE_URL=postgres://life_controller:<URL-encoded password>@db:5432/life_controller
DJANGO_SECRET_KEY=<strong random value>
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=109.235.65.91,localhost,backend
CORS_ALLOWED_ORIGINS=http://109.235.65.91:3000
CSRF_TRUSTED_ORIGINS=http://109.235.65.91:3000
BACKEND_PORT=8000
FRONTEND_PORT=3000
NEXT_PUBLIC_API_URL=http://109.235.65.91:8000
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/0
MINIO_ROOT_USER=<strong random value>
MINIO_ROOT_PASSWORD=<strong random value>
MINIO_BUCKET=life-controller-media
MINIO_ENDPOINT_URL=http://minio:9000
MINIO_PUBLIC_URL=
MINIO_USE_SSL=False
```

URL-encode any reserved characters in the database password used in `DATABASE_URL`. Keep `/opt/life-controller/.env` readable only by the deployment account. That account needs permission to run Docker commands and write to `/opt/life-controller`.

The app is served over HTTP on ports 3000 and 8000. Add a domain and TLS reverse proxy before using it for public accounts or sensitive data.

## GitHub Actions deployment

`.github/workflows/deploy.yml` runs backend lint and a production frontend build for pull requests and pushes to `main`. A successful push to `main` deploys the source over SSH, builds the production images on the server, and restarts Compose. Configure these repository Actions secrets:

- `DEPLOY_USER`: SSH account on the server.
- `DEPLOY_SSH_KEY`: private key authorized for that account.
- `DEPLOY_KNOWN_HOSTS`: pinned `known_hosts` entry for `109.235.65.91`.

The deployment account must be able to run `docker compose` without an interactive password prompt. The first deployment requires Docker and the server `.env` to be set up as described above.

## Manual start

From `/opt/life-controller`, run:

```sh
docker compose --env-file .env -f compose.prod.yml up -d --build
```
