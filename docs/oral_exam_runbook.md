# Oral exam runbook

This runbook is for the Phase III oral exam. It has the demo sequence, a change-and-redeploy rehearsal, the exam rules and a pre-exam checklist.

TODO (#41): replace the placeholders with the live addresses.

| Placeholder | Value |
| --- | --- |
| `<WEB_URL>` | TODO (#41): live Streamlit URL |
| `<API_URL>` | `https://trackstack-api-lh8d.onrender.com`. TODO (#41): confirm it serves Phase III |

Wake both services about 30 minutes before the exam by opening `<API_URL>/health` and `<WEB_URL>`, because Render's free tier puts them to sleep.

## Demo sequence

This takes about 10 minutes. Every step uses the live URLs. The expected numbers assume the unmodified Phase I dataset. The details for each step are in the [acceptance checklist](phase3_acceptance_checklist.md#manual-checks).

| Step | Do | Expect |
| --- | --- | --- |
| 1 | Open `<WEB_URL>` in a private window, then `<WEB_URL>/parking-areas` | Only **Login** and **Sign up** are available |
| 2 | **Sign up** with a team member's real email | "Account created for …" |
| 3 | **Login** with a wrong password, then with the right one | "Incorrect email or password.", then the Tracking and Maps pages |
| 4 | **Maps › Parking areas**. Select a polygon | 224 areas. The selected area's ID and capacity are shown |
| 5 | Apply bbox `-67.145,18.195,-67.135,18.205` | 56 areas, the same on the map and in the table |
| 6 | **Maps › Road segments**. Select a line, then apply the same bbox | The street name and speed limit, then 183 roads on the map and in the table |
| 7 | **Tracking › Latest pings**. Select a dot | 30 vehicles, one row each. Shows `vehicle_id`, `plate_number`, `ping_id`, `ts` and `speed_kph` |
| 8 | Apply bbox `-67.15,18.18,-67.13,18.21` | 7 vehicles. Vehicle 4 is not shown although it has older pings in the box ([M6](phase3_acceptance_checklist.md#m6-latest-pings-bbox)) |
| 9 | **Tracking › Vehicle breadcrumb**: vehicle `4`, `2025-11-28T11:47:00Z` to `2025-11-28T13:16:00Z` | A trail from green to red and "Trip IDs: 31, 32, 33" (confirm against `GET <API_URL>/api/v1/vehicles/4/trips` with the same range) |
| 10 | **Tracking › Daily ping counts** | 62 bars from 2025-10-25 to 2026-02-17, adding up to 28,041 |
| 11 | Open `<API_URL>/docs` and the Render dashboard | The API serves Phase II and Phase III, and all three services are live |

## Change-and-redeploy rehearsal

The examiner can ask for a database change, an API change, a frontend change, or more than one. Rehearse each change locally first, then on the cloud. A change counts only when it shows on the live URLs.

Every member should be able to do all three. The suggested lead is the member who wrote that layer.

| Change | Suggested lead | Rehearsed locally | Rehearsed on cloud |
| --- | --- | --- | --- |
| Data | Kenneth | | |
| API | Ian | | |
| Frontend | Wilson | | |

### 1. Project-consistent data change

Change the capacity of a real parking area, then put the old value back. This adds no rows.

1. Choose a parking area and note its current capacity with `GET <API_URL>/api/v1/parking-areas/{id}`.
2. Change it with `PUT <API_URL>/api/v1/parking-areas/{id}` and the body `{"capacity": <old + 10>}`. If the examiner asks for SQL instead, run `UPDATE projectfall2026.parking_area SET capacity = … WHERE parking_area_id = …;` in a session connected to the Render database.
3. **Redeploy:** none, because data changes are live right away.
4. **Verify:** in `<WEB_URL>`, open **Maps › Parking areas**, reload, and select that area. The new capacity appears in the details and in the table.
5. Put the old capacity back and verify again.

Rehearse inserts, such as a new ping that becomes a vehicle's latest location, only on the local Docker database. On the cloud, insert data only when the examiner asks, and make it consistent with the dataset.

### 2. API change

Add an optional `name` filter to `GET /api/v1/maps/parking-areas`. The parking DAO already accepts `name` in `list_parking_areas` and `count_parking_areas`.

1. Create a branch. Add `name` to the parking map's query model in `backend/handler/map_data.py` and pass it to both the list call and the count call.
2. Add a test next to the parking tests in `tests/test_phase3_acceptance.py`. Run `python -m pytest tests -q --ignore=tests/api` and `ALLOW_WRITES=1 python -m pytest tests/api -q` against the local API on Docker.
3. **Redeploy:** merge to `main`, then let Render auto-deploy the API or select **Manual Deploy → Deploy latest commit**. Wait until the deploy log shows the service is live.
4. **Verify:** call `GET <API_URL>/api/v1/maps/parking-areas?name=<part of a name>` with a bearer token and check that `count` drops. Then run `API_BASE_URL=<API_URL> python -m pytest tests/api -q` to show that the Phase II endpoints still work.

### 3. Frontend change

Show a vehicle count above the latest pings table.

1. Create a branch. In `render_latest_pings` in `web_application/tracking_views.py`, add `st.caption(f"{len(markers)} vehicles on the map and in the table.")` before the map.
2. Run `python -m pytest tests/web tests/unit/test_tracking_views.py -q`, then `streamlit run app.py` against the local API.
3. **Redeploy:** merge to `main`, then let Render auto-deploy the web app or deploy it by hand.
4. **Verify:** reload **Tracking › Latest pings** on `<WEB_URL>`. The caption says 30 vehicles, and 7 after you apply the step 8 bbox.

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
- [ ] The [acceptance checklist](phase3_acceptance_checklist.md) has a cloud result for every row.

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
- [ ] All three services answer: `<API_URL>/health`, `<API_URL>/docs` and `<WEB_URL>`.
- [ ] The read-only Phase II suite passes against `<API_URL>`.
- [ ] AI coding agents are closed or turned off on both laptops.
