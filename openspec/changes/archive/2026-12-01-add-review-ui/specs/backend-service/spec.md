# Spec Delta

## ADDED Requirements

### Requirement: Built UI served by the backend
The service SHALL accept an optional `FRONTEND_DIST_DIR` naming a built UI folder. When it is set, the service SHALL serve that folder's files, and serve its `index.html` for any other path outside `/api`. Unknown `/api` paths SHALL still return 404 JSON. A configured folder without `index.html` SHALL fail startup with a message naming the setting.

#### Scenario: Client-side route reload
- **WHEN** `FRONTEND_DIST_DIR` points to a built UI and the browser requests `/drafts/abc`
- **THEN** the response is 200 with the UI's `index.html`

#### Scenario: Unknown API path
- **WHEN** a client requests `/api/nope` with `FRONTEND_DIST_DIR` set
- **THEN** the response is 404 and is not the UI's `index.html`

#### Scenario: Not set
- **WHEN** the service starts without `FRONTEND_DIST_DIR`
- **THEN** only `/api` routes are served

#### Scenario: Missing build
- **WHEN** `FRONTEND_DIST_DIR` points to a folder without `index.html`
- **THEN** startup fails with a message naming `FRONTEND_DIST_DIR`
