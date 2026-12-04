# deployment Specification

## Purpose

Defines how Spec-to-Backlog is packaged and started on the target machine: one container image that serves both the UI and the API, run with Docker Compose next to an external vLLM server.

## Requirements

### Requirement: Single image
The repository SHALL contain a `Dockerfile` that builds the UI and the backend into one image. The image SHALL serve the UI and the API on port 8000, run as a non-root user, keep the SQLite database under `/data`, and include the seed `prompts/` and `rules/`. It SHALL NOT contain `.env` files, `node_modules`, test files or the database.

#### Scenario: Build and serve
- **WHEN** the image is built and started with `LLM_PROVIDER=fake`
- **THEN** `GET /api/health` answers 200, `/` serves the UI, and `/settings/rules` serves the UI too

### Requirement: Health check
The image SHALL declare a container health check that calls `/api/health` and never contacts vLLM or Jira.

#### Scenario: Healthy container
- **WHEN** the container has started
- **THEN** Docker reports it healthy within 60 seconds

### Requirement: Compose setup
The repository SHALL contain a `docker-compose.yml` with one service that builds the image, reads `backend/.env`, publishes port 8000 (configurable), mounts a named volume at `/data`, and restarts unless stopped. vLLM SHALL NOT be part of it.

#### Scenario: Data survives a restart
- **WHEN** a draft is created, and the stack is stopped and started again with `docker compose down` and `docker compose up -d` (without removing volumes)
- **THEN** the draft and the Settings versions are still there
