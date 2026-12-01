# Production deployment

The production stack is in `compose.prod.yml`. PostgreSQL, Redis, and uploaded files live in Docker volumes. Only the web app and API ports are published. The frontend uses Next.js standalone output, and the backend copies only its locked runtime environment into the final image. No current model uses S3 object storage; media uses Django's local filesystem storage.

## First server setup

From an existing root session on `109.235.65.91`, run `scripts/provision-deploy-user.sh` from this repository. It creates the locked `life-controller-deploy` account, authorizes the deployment key, installs Docker Engine and Compose from Docker's official Debian/Ubuntu repository when needed, and prepares `/opt/life-controller`. It does not remove existing Docker data.

The workflow sends a generated production `.env` as a GitHub secret on first deployment. An existing server `.env` is preserved. The app is served over HTTP on ports 3000 and 8000; add a domain and TLS reverse proxy before using it for public accounts or sensitive data.

## GitHub Actions deployment

`.github/workflows/deploy.yml` runs backend lint and a production frontend build for pull requests and pushes to `main`. A successful push to `main` deploys the source over SSH, builds the production images on the server, and restarts Compose. The repository Actions secrets are:

- `DEPLOY_USER`: SSH account on the server.
- `DEPLOY_SSH_KEY`: private key authorized for that account.
- `DEPLOY_KNOWN_HOSTS`: pinned `known_hosts` entry for `109.235.65.91`.
- `PRODUCTION_ENV`: generated production environment used only if the server does not already have `.env`.

After running the bootstrap script, push to `main` or run the workflow manually to deploy.

## Manual start

From `/opt/life-controller`, run:

```sh
docker compose --env-file .env -f compose.prod.yml up -d --build
```
