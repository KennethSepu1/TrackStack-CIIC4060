# TrackStack web app

The Streamlit frontend for the TrackStack API. It is a separate project from `backend/`. It gets all of its data through the REST API and never connects to the database.

| File | Purpose |
| --- | --- |
| `app.py` | Entry point and navigation. Logged-out visitors see only Login and Sign up. The tracking and map pages appear only after the API accepts the session. |
| `auth.py` | Signup and login forms, the session check, and logout |
| `api_client.py` | The shared HTTP client: API address, timeouts, error messages, bearer token, and `load_items` |
| `helpers.py` | Bounding box validation and result/pagination helpers |
| `tracking_views.py` | Tracking pages (#40) |
| `map_views.py` | Parking area and road segment pages: bbox form, map, selection details and a matching table (#39) |

## Run locally

1. Start the local Docker database and the API from the repository root by following "Local database" in the [main README](../README.md). Before starting the API, set `TRACKSTACK_SESSION_SECRET` to a random value of at least 32 bytes ([Phase III API](../docs/phase3_endpoints.md)), or login returns 503:

   ```sh
   export TRACKSTACK_SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
   python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
   ```

2. In a second terminal, start the app from this folder:

   ```sh
   cd web_application
   python -m pip install -r requirements.txt
   streamlit run app.py
   ```

   Streamlit opens <http://localhost:8501>. Without any configuration, the app calls the local API at `http://127.0.0.1:8000`.

Create test accounts only on the local API, never on the deployed one.

## Use a different API

The app reads `TRACKSTACK_API_URL` (the address without `/api/v1`) from the environment first, then from `.streamlit/secrets.toml`:

```sh
TRACKSTACK_API_URL=https://trackstack-api-lh8d.onrender.com streamlit run app.py
```

To use the secrets file instead, copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and fill in the value. Streamlit only finds that file when you run it from this folder. `secrets.toml` is git-ignored, so don't commit it.

## Deploy on Render

The [published Streamlit service](https://trackstack-web-i04c.onrender.com/) uses
`trackstack-api-lh8d.onrender.com` as its API. The Render Dashboard build command
installs `web_application/requirements.txt` and its start command changes to
`web_application` before running Streamlit.

The [Render Blueprint](../render.yaml) defines a Python web service for Streamlit.
For an existing dashboard-managed setup, use these settings on the Streamlit
service after the API rollout in the [database changelog](../docs/database_changelog.md#render-database-rollout-41).

| Setting | Value |
| --- | --- |
| Branch | `main` |
| Root directory | `web_application` |
| Build command | `python -m pip install -r requirements.txt` |
| Start command | `python -m streamlit run app.py --server.address=0.0.0.0 --server.port="$PORT" --server.headless=true` |
| Health check path | `/_stcore/health` |
| `PYTHON_VERSION` | `3.13.17` |
| `TRACKSTACK_API_URL` | `https://trackstack-api-lh8d.onrender.com` |

Set `TRACKSTACK_SESSION_SECRET` on the API service. After a frontend change,
redeploy the frontend from its Render service page and check that the live URL
loads the sign-in screen. Use an authorized project account to verify the
authenticated pages against the live API.

## Tests

From the repository root:

```sh
python -m pip install -r web_application/requirements.txt
python -m pytest tests/web tests/unit/test_tracking_views.py -q
```

The tests use a fake HTTP layer and Streamlit's `AppTest`, so they need no API or database. If Streamlit is not installed, they are skipped.

## Adding a protected page

Write a render function that takes the loader, as `tracking_views.py` and `map_views.py` do, and register it in `protected_pages()` in `app.py`:

```python
def render_my_page(load_items):
    rows = load_items("/maps/parking-areas", {"bbox": "-67.2,18.1,-67.05,18.3"})
```

`load_items(path, params)` takes a path relative to `/api/v1`, sends the session token, and returns the items from every page. It raises `LookupError` on a 404 and `RuntimeError` on any other failure. When the session has expired, it sends the user back to Login by itself. Catch only `LookupError` and `RuntimeError`, never a bare `Exception`, or the expired-session redirect is swallowed.
