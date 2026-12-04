# Car Tracking (TrackStack)

TrackStack tracks vehicles in the Mayagüez area and shows the data on maps, tables and charts. It is built in three layers:

1. **Phase I:** a PostgreSQL 17 + PostGIS database loaded with the official Car Tracking dataset.
2. **Phase II:** a FastAPI REST API. Requests go through routes, then handlers, then DAOs. All SQL is in `backend/dao`, and no ORM is used.
3. **Phase III:** a Streamlit web app in [web_application/](web_application/). It gets all of its data through the REST API and never connects to the database.

All three run on Render, in the order Streamlit → REST API → PostgreSQL/PostGIS.

## Team

| Member            | Phase II                              | Phase III                                                                                                        |
| ----------------- | ------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| Ian Ramos         | FastAPI routes and handlers           | Auth, map, breadcrumb and daily count endpoints; Streamlit tracking pages                                        |
| Kenneth Sepulveda | DAOs, schema and Render deployment    | Account migration and DAO; latest ping, parking, road and daily count queries                                    |
| Wilson Morales    | Testing, validation and documentation | Streamlit foundation (signup, login, session gate); parking and road maps; acceptance tests and documentation  |

Kenneth Sepulveda deployed the Streamlit frontend and Phase III API on Render
and applied the account migration to the existing PostgreSQL service.

## Live services

| Service       | Address                                                                                                     |
| ------------- | ----------------------------------------------------------------------------------------------------------- |
| Web app       | <https://trackstack-web-i04c.onrender.com/>                                                                  |
| REST API      | <https://trackstack-api-lh8d.onrender.com>, with docs at `/docs` and a health check at `/health`            |
| Database      | Render PostgreSQL 17 + PostGIS. See [Database access](#database-access)                                     |

On the Render free tier, a sleeping service can take about a minute to answer the first request.

The API has 39 Phase II operations under `/api/v1`, listed in [docs/phase2_endpoints.md](docs/phase2_endpoints.md). Trip time filters return trips that overlap the requested range. The default page size is 20, or 15000 for `/api/v1/road-segments/geojson`. The Phase III additions (signup, login, session, map data, breadcrumb, daily counts) are in [docs/phase3_endpoints.md](docs/phase3_endpoints.md). They require a bearer token, and the Phase II endpoints keep their original contracts.

## Database access

| Setting  | Value                                                     |
| -------- | --------------------------------------------------------- |
| Service  | Render PostgreSQL `car-tracking`                          |
| Host     | `dpg-db8p4eks728c73aic0f0-a.virginia-postgres.render.com` |
| Port     | `5432`                                                    |
| Database | `car_tracking_o82k`                                       |
| User     | `car_tracking_o82k_user`                                  |
| Password | Shared separately by email                                |
| Schema   | `projectfall2026`                                         |
| SSL mode | `require`                                                 |

Geometry is stored in SRID 4326. Schema and data changes are recorded in the [database changelog](docs/database_changelog.md).

## Web application

After login, the app has these pages:

| Section  | Page               | Shows                                                                                       |
| -------- | ------------------ | ------------------------------------------------------------------------------------------- |
| Tracking | Latest pings       | Each vehicle's most recent ping on a map and in a matching table, with a bbox filter         |
| Tracking | Vehicle breadcrumb | One vehicle's trail between two timestamps, and the trip IDs it belongs to                  |
| Tracking | Daily ping counts  | A bar chart of pings per UTC day                                                            |
| Maps     | Parking areas      | Parking polygons, the selected area's ID and capacity, a bbox filter and a matching table   |
| Maps     | Road segments      | Road lines, the selected road's street name and speed limit, a bbox filter and a matching table |

Logged-out visitors see only **Login** and **Sign up**. More detail is in [web_application/README.md](web_application/README.md).

## Environment variables

Only the names are listed here. Never commit their values.

| Name                        | Used by          | Purpose                                                                                     |
| --------------------------- | ---------------- | ------------------------------------------------------------------------------------------- |
| `DATABASE_URL`              | API, ETL         | PostgreSQL connection string                                                                |
| `TRACKSTACK_SESSION_SECRET` | API              | Key that signs login tokens, at least 32 random bytes. Without it, login returns 503        |
| `PORT`                      | API container    | Port to listen on. Render sets it, and the default is 8000                                  |
| `TRACKSTACK_API_URL`        | Web app          | API address without `/api/v1`. Read from the environment, then `web_application/.streamlit/secrets.toml`. Defaults to `http://127.0.0.1:8000` |
| `PYTHON_VERSION`            | Web app on Render | Python version for the Render build. Set to `3.13.17`                                      |
| `TEST_DATABASE_URL`         | Tests            | Local Docker database for the integration tests                                             |
| `API_BASE_URL`              | Tests            | API for `tests/api`. Defaults to `http://127.0.0.1:8000`                                     |
| `ALLOW_WRITES`              | Tests            | Set to `1` to run the write tests in `tests/api`. They are skipped for addresses that aren't local |
| `PYTHON`                    | Setup script     | Optional Python interpreter for `scripts/setup_test_db.sh`                                  |

## Run locally

Use Python 3.11 or later. Run the commands from the repository root unless a step says otherwise. On Windows, use Git Bash or WSL.

1. Install the dependencies:

   ```sh
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install -r requirements-dev.txt -r web_application/requirements.txt
   ```

2. Build the local database. It runs in Docker on port `55433` with the Phase I data and every migration. The script rebuilds it from scratch on each run.

   ```sh
   scripts/setup_test_db.sh
   export DATABASE_URL='postgresql://etl_test:local_test_only@127.0.0.1:55433/ciic4060_test'
   export TEST_DATABASE_URL="$DATABASE_URL"
   ```

3. Start the API:

   ```sh
   export TRACKSTACK_SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
   python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
   ```

4. In a second terminal, start the web app. It opens at <http://localhost:8501> and uses the local API.

   ```sh
   cd web_application
   streamlit run app.py
   ```

To remove the database, run `docker compose -p ciic4060-stage2 down -v`. All test writes and data changes go to this Docker database, never to Render.

## Tests

| Run | Command |
| --- | --- |
| Unit, web and Docker database tests | `python -m pytest tests -q --ignore=tests/api` |
| Phase II API suite, with writes, against the local API | `ALLOW_WRITES=1 python -m pytest tests/api -q` |
| Phase II API suite, read-only, against the deployed API | `API_BASE_URL=https://trackstack-api-lh8d.onrender.com python -m pytest tests/api -q` |

Before you use `ALLOW_WRITES=1`, make sure the API you are testing was started with the Docker `DATABASE_URL`. The [Phase III acceptance checklist](docs/phase3_acceptance_checklist.md) maps every acceptance criterion in the spec to a test or a manual check, and records the local and cloud results.

The December 3, 2026 cloud runs verified signup and login, the maps and matching
tables, latest pings with a bbox filter, the breadcrumb trail, and the daily ping
chart. All 133 read-only Phase II API tests passed against Render. Render now reports all 4,086
official road segments after the two extra rows (IDs 4087 and 4088) were removed. See the
[cloud run log](docs/phase3_acceptance_checklist.md#cloud-run-log) and
[failures](docs/phase3_acceptance_checklist.md#failures-and-retests).

## Deployment

| Service  | How it runs on Render                                                                                                    | Environment variables                        |
| -------- | ------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------- |
| Database | Render PostgreSQL 17 with PostGIS                                                                                        | n/a                                          |
| API      | Docker web service from the root `Dockerfile`, which builds only `backend/`. Defined in [render.yaml](render.yaml)       | `DATABASE_URL`, `TRACKSTACK_SESSION_SECRET`  |
| Web app  | Python 3.13 web service with a start command that runs Streamlit from `web_application/`. See the [Render settings](web_application/README.md#deploy-on-render) | `TRACKSTACK_API_URL`, `PYTHON_VERSION` |

- Apply database changes by hand using the [changelog](docs/database_changelog.md#render-database-rollout-41). The Phase III account migration is applied to Render PostgreSQL.
- The API Blueprint binds `DATABASE_URL` to `car-tracking` and generates `TRACKSTACK_SESSION_SECRET` if it is missing. The separate Streamlit service is maintained in the Render dashboard.
- Both services report auto-deploy enabled for `main`. For a manual rollout, choose **Manual Deploy → Deploy latest commit** on the corresponding Render service and check its live URL after the deployment reaches **Live**.

The [oral exam runbook](docs/oral_exam_runbook.md) has the demo sequence and a change-and-redeploy rehearsal.

## Phase I loading and validation

```sh
python -m ETL inspect
python -m ETL load --data-dir phase1_official_dataset --schema public --batch-size 5000
python -m ETL validate --schema projectfall2026
```

`load` imports the tables in dependency order in one transaction and compares every stored value with the Parquet data. `validate` checks existing data without inserting anything. Both read `DATABASE_URL`. The Render data passed validation for all 11 tables and 32,752 records, and the Phase II migration was applied to Render on November 7, 2026. See [VALIDATION.md](VALIDATION.md).

## Documentation

- [Database changelog](docs/database_changelog.md)
- [Phase III acceptance checklist](docs/phase3_acceptance_checklist.md)
- [Oral exam runbook](docs/oral_exam_runbook.md)
- [Phase II endpoints](docs/phase2_endpoints.md) and [Phase III endpoints](docs/phase3_endpoints.md)
- [Phase III DAO integration guide](docs/phase3_dao_contract.md)
- [Phase I validation](VALIDATION.md)
