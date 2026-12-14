# Phase 6: Packaging

## What I built

- A two-stage **Dockerfile**. The first stage installs everything and
  downloads the FinBERT model. The second stage copies only what is needed
  and runs as a non-root user. It reads `PORT`, has a health check, and
  runs fully offline.
- **docker-compose** with three services: API, worker and Postgres.
- **GitHub Actions CI**: lint, tests and a Docker build on every push. The
  build job also starts the container and calls `/health`.
- **docs/deploy.md**: steps for Render, Railway, Fly.io and a plain VPS.

## Interesting problem

PyTorch from the default index pulls in GPU libraries worth several
gigabytes. The app runs on the CPU, so I pointed uv at the CPU-only PyTorch
build. That keeps the image smaller and the build faster. The same image
runs both the API and the worker; only the start command changes.

## Number worth sharing

The model loads in 2.8 seconds inside the container, with no network
access. Image size: about 870 MB compressed.
