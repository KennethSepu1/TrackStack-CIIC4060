# Oral exam runbook

This runbook is for the Phase III oral exam. It has the demo sequence, a change-and-redeploy rehearsal, the exam rules and a pre-exam checklist.

| Service | Live URL |
| --- | --- |
| Web app | <https://trackstack-web-i04c.onrender.com/> |
| REST API | <https://trackstack-api-lh8d.onrender.com>, with `/docs` and `/health` |
| Database | Render PostgreSQL `car-tracking`. See the [README](../README.md#database-access) |

Both web services auto-deploy from `main`. Wake them about 30 minutes before the exam by opening <https://trackstack-api-lh8d.onrender.com/health> and <https://trackstack-web-i04c.onrender.com/>, because Render's free tier puts them to sleep.

## Demo sequence

This takes about 10 minutes. Every step uses the live URLs. The details for each step are in the [acceptance checklist](phase3_acceptance_checklist.md#manual-checks).

| Step | Do | Expect |
| --- | --- | --- |
| 1 | Open <https://trackstack-web-i04c.onrender.com/> in a private window, then <https://trackstack-web-i04c.onrender.com/parking-areas> | Only **Login** and **Sign up** are available |
| 2 | **Sign up** with a team member's real email | "Account created for …" |
| 3 | **Login** with a wrong password, then with the right one | "Incorrect email or password.", then the Tracking and Maps pages |
| 4 | **Maps › Parking areas**. Select a polygon | 224 areas. The selected area's ID and capacity are shown |
| 5 | Apply bbox `-67.145,18.195,-67.135,18.205` | 56 areas, the same on the map and in the table |
| 6 | **Maps › Road segments**. Select a line, then apply the same bbox | 4,088 roads before the filter (see [Road count](#road-count)). The street name and speed limit, then 183 roads on the map and in the table |
| 7 | **Tracking › Latest pings**. Select a dot | 30 vehicles, one row each. Shows `vehicle_id`, `plate_number`, `ping_id`, `ts` and `speed_kph` |
| 8 | Apply bbox `-67.15,18.18,-67.13,18.21` | 7 vehicles. Vehicle 4 is not shown although it has older pings in the box ([M6](phase3_acceptance_checklist.md#m6-latest-pings-bbox)) |
| 9 | **Tracking › Vehicle breadcrumb**: vehicle `1`, start `2025-11-10T02:56:53Z`, end `2025-11-10T03:08:05Z` | A trail from green to red, 225 rows in the table, and "Trip ID: 8" |
| 10 | **Tracking › Daily ping counts** | 62 bars from 2025-10-25 to 2026-02-17, adding up to 28,041 |
| 11 | Open <https://trackstack-api-lh8d.onrender.com/docs> and the Render dashboard | 47 operations (39 Phase II, 8 Phase III), and all three services are live |

To confirm step 9 from the API, open <https://trackstack-api-lh8d.onrender.com/api/v1/vehicles/1/trips?from_ts=2025-11-10T02:56:53Z&to_ts=2025-11-10T03:08:05Z>. It returns only trip 8, which starts and ends at those two timestamps.

### Road count

Render has 4,088 road segments. The Phase I dataset and local Docker have 4,086. The extra rows are IDs 4087 and 4088 ("NET Road …", created on November 15 and 19, 2026). They are not Phase I data. They lie outside the demo bbox, so steps 5 and 6 still show 56 and 183. See [Failures and retests](phase3_acceptance_checklist.md#failures-and-retests).

## Change-and-redeploy rehearsal

The examiner can ask for a database change, an API change, a frontend change, or more than one. Rehearse each change locally first, then on the cloud. A change counts only when it shows on the live URLs.

Every member should be able to do all three. The suggested lead is the member who wrote that layer.

| Change | Suggested lead | Rehearsed locally | Rehearsed on cloud |
| --- | --- | --- | --- |
| Data | Kenneth | | |
| API | Ian | | |
| Frontend | Wilson | | |

**How to redeploy.** Both the API (`trackstack-api`) and the web app auto-deploy when `main` changes. To deploy by hand, open the service in the Render dashboard and choose **Manual Deploy → Deploy latest commit**. Wait until the deploy reaches **Live**, then check the live URL.

### 1. Project-consistent data change

Change the capacity of a real parking area, then put the old value back. This adds no rows.

1. Choose a parking area and note its current capacity with `GET https://trackstack-api-lh8d.onrender.com/api/v1/parking-areas/{id}`.
2. Change it with `PUT https://trackstack-api-lh8d.onrender.com/api/v1/parking-areas/{id}` and the body `{"capacity": <old + 10>}`. If the examiner asks for SQL instead, run `UPDATE projectfall2026.parking_area SET capacity = … WHERE parking_area_id = …;` in a session connected to the Render database.
3. **Redeploy:** none, because data changes are live right away.
4. **Verify:** on the web app, open **Maps › Parking areas**, reload, and select that area. The new capacity appears in the details and in the table.
5. Put the old capacity back and verify again.

Rehearse inserts, such as a new ping that becomes a vehicle's latest location, only on the local Docker database. On the cloud, insert data only when the examiner asks, and make it consistent with the dataset.

### 2. API change

Add an optional `name` filter to `GET /api/v1/maps/parking-areas`. The parking DAO already accepts `name` in `list_parking_areas` and `count_parking_areas`.

1. Create a branch. Add `name` to the parking map's query model in `backend/handler/map_data.py` and pass it to both the list call and the count call.
2. Add a test next to the parking tests in `tests/test_phase3_acceptance.py`. Run `python -m pytest tests -q --ignore=tests/api` and `ALLOW_WRITES=1 python -m pytest tests/api -q` against the local API on Docker.
3. **Redeploy:** merge to `main`. Render auto-deploys the API, or deploy it by hand. Wait for **Live**, then open <https://trackstack-api-lh8d.onrender.com/health>.
4. **Verify:** call `GET https://trackstack-api-lh8d.onrender.com/api/v1/maps/parking-areas?name=<part of a name>` with a bearer token and check that `count` drops. Then run `API_BASE_URL=https://trackstack-api-lh8d.onrender.com python -m pytest tests/api -q` to show that the Phase II endpoints still work (133 passed, 268 skipped).

### 3. Frontend change

Show a vehicle count above the latest pings table.

1. Create a branch. In `render_latest_pings` in `web_application/tracking_views.py`, add `st.caption(f"{len(markers)} vehicles on the map and in the table.")` before the map.
2. Run `python -m pytest tests/web tests/unit/test_tracking_views.py -q`, then `streamlit run app.py` against the local API.
3. **Redeploy:** merge to `main`. Render auto-deploys the web app, or deploy it by hand. Wait for **Live**, then check that the web app loads the sign-in screen.
4. **Verify:** log in and reload **Tracking › Latest pings**. The caption says 30 vehicles, and 7 after you apply the step 8 bbox.

To undo a rehearsal change, use `git revert` and redeploy.

## Exam rules

These come from the Phase III spec.

- **One attempt.** Each team gets one oral exam for Phase III. There is no second attempt.
- **Everyone attends.** An absent member gets an F in Phase III and fails the class.
- **Mirrored screen sharing.** The presenter shares a mirrored screen, not an extended one. If the screen isn't shared, the evaluation ends right away.
- **Equipment.** Bring your own laptop to make and deploy changes, plus a backup laptop.
- **No AI coding agents** during the exam. Close Claude Code, Copilot and similar tools before it starts.
- **Cloud only.** Live changes must be deployed and shown on the cloud URLs. A change on localhost does not count, and failing the live redeployment challenge costs 100 points.
- **Individual questions.** Each student can be asked to explain the submitted code. Up to 5 points can be deducted per student.

## Pre-exam checklist

### Repository

- [ ] All Streamlit source code is in a folder named exactly `web_application`.
- [ ] The updated `backend/` source is on `main`.
- [ ] [docs/database_changelog.md](database_changelog.md) describes every schema and data change, including the Render rollout from #41.
- [ ] The README has the live frontend URL, the API base URL, the database host and service, deployment steps, environment variable names and testing steps. It has no TODOs left.
- [ ] No secrets are committed. `.streamlit/secrets.toml` and `.env` are git-ignored, and `git grep -i password` shows no real values.
- [ ] The [acceptance checklist](phase3_acceptance_checklist.md) has a cloud `Pass` for every row.

### Team

- [ ] All three members have joined the team repository on GitHub Classroom.
- [ ] Each member has recorded contributions on `main`. Check with `git shortlog -sn --no-merges main`. The three members had 15, 14 and 11 commits on 2026-12-03.
- [ ] Each member can explain the code they submitted and do their deployment steps:

| Member | Code to explain | Can redeploy | Checked |
| --- | --- | --- | --- |
| Ian Ramos | Auth, map, breadcrumb and daily count routes and handlers; Streamlit tracking pages | API, web app | |
| Kenneth Sepulveda | Schema, migrations, DAOs and SQL; Render database | Database, API | |
| Wilson Morales | Streamlit foundation, auth gate, parking and road pages; tests | Web app, API | |

### Exam day

- [ ] Both laptops can open the Render dashboard, push to GitHub and run the local Docker database and tests.
- [ ] All three services answer: <https://trackstack-api-lh8d.onrender.com/health>, <https://trackstack-api-lh8d.onrender.com/docs> and <https://trackstack-web-i04c.onrender.com/>.
- [ ] The read-only Phase II suite passes against the live API: `API_BASE_URL=https://trackstack-api-lh8d.onrender.com python -m pytest tests/api -q` gives 133 passed and 268 skipped.
- [ ] AI coding agents are closed or turned off on both laptops.
