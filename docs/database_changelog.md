# Database changelog

## Phase III · User accounts (#32)

`SQL/phase3_user_accounts.sql` adds `projectfall2026.user_account` with a generated
`user_id`, a unique normalized `email`, and a salted `password_hash`. It leaves the
11 tracking tables and all existing data, IDs and geometry untouched. The migration
can be reapplied without clearing registered accounts.

Apply it after `SQL/phase2_schema_and_ids.sql` has established the project schema.
To apply it to a disposable local database that already has the Phase II schema:

```bash
psql "$DATABASE_URL" -X -v ON_ERROR_STOP=1 -f SQL/phase3_user_accounts.sql
```

### Handler integration (#35)

- Import `UserDAO` and `DuplicateEmailError` from `backend.dao.user`.
- `create_user(email=..., password=...)` returns `{"user_id": ..., "email": ...}`.
  It raises `DuplicateEmailError` for a normalized email already in use and
  `ValueError` for invalid input. Catch the duplicate exception first.
- `authenticate_user(email=..., password=...)` returns the same fields for valid
  credentials. A missing account, wrong password or invalid input returns `None`.
- Email identifiers use ASCII, are trimmed and lowercased, and can be up to 254
  characters. Passwords use 1–1024 characters at the storage layer and preserve
  spaces and case. The handler owns the signup policy and HTTP responses.
- Storage uses PBKDF2-HMAC-SHA256 with 600,000 iterations and an independent random
  salt per account. The DAO keeps passwords and hashes out of returned records.

## Phase III · Spatial and tracking reads (#33 and #34)

- #33 selects the latest recorded ping per vehicle, breaking timestamp ties by
  greatest `ping_id`, before applying the bounding box. Parking polygons and
  road lines match when they intersect the box, including its boundary.
- #34 groups recorded timestamps by UTC date and counts the pings on each date.
  Breadcrumbs use the existing vehicle ping and trip reads. They sort pings by
  `(ts, ping_id)` and include the IDs of same-vehicle trips whose intervals
  contain each ping timestamp.

These are read-only changes on the Phase II tables. The user account table is
the Phase III schema migration to apply on Render.

## Render database rollout (#41)

Run from the repository root in a Bash shell with PostgreSQL 17 client tools
and the Python dependencies installed. Use the direct external connection
settings from the Render database dashboard. Configure a private libpq service
named `trackstack-render` with its host, port, database, user and `sslmode=require`.
Configure `trackstack-restore` for an empty, disposable local PostgreSQL 17
database with PostGIS available. Keep passwords in a private libpq password
file outside the repository. [Render database connections](https://render.com/docs/postgresql-creating-connecting) · [PostgreSQL service file](https://www.postgresql.org/docs/17/libpq-pgservice.html) · [PostgreSQL password file](https://www.postgresql.org/docs/17/libpq-pgpass.html)

1. Verify the Render target and establish the dataset baseline. The ETL
   validator compares the 11 official tables against the Parquet data, including
   IDs and geometry. It uses temporary tables and takes locks, so run it during
   a quiet period. If the validator reports a difference, inspect the affected
   rows in the backup against the official data before applying the migration.
   Record pre-existing differences separately from the migration results.

   ```bash
   psql -X -w --dbname='service=trackstack-render' -c '\conninfo'
   DATABASE_URL='service=trackstack-render' python -m ETL validate --schema projectfall2026
   ```

2. Save a custom-format backup in a private directory outside Git. List the
   archive, verify that the restore service points to your disposable local
   database, then restore it and rehearse the migration there. A successful
   restore followed by ETL validation checks the backup's data as well as the
   migration. [Render backup guidance](https://render.com/docs/postgresql-backups)

   ```bash
   umask 077
   backup_dir="$HOME/.local/share/trackstack-backups"
   mkdir -p "$backup_dir"
   backup="$backup_dir/trackstack-before-phase3-$(date -u +%Y%m%dT%H%M%SZ).dump"
   pg_dump -w --dbname='service=trackstack-render' --format=custom --file="$backup"
   pg_restore --list "$backup" > "$backup.list"
   psql -X -w --dbname='service=trackstack-restore' -c '\conninfo'
   pg_restore -w --dbname='service=trackstack-restore' --single-transaction \
     --no-owner --no-privileges "$backup"
   psql -X -w -v ON_ERROR_STOP=1 --dbname='service=trackstack-restore' \
     -f SQL/phase3_user_accounts.sql
   DATABASE_URL='service=trackstack-restore' python -m ETL validate --schema projectfall2026
   ```

3. After the rehearsal passes, apply the same migration to Render. Repeat the
   ETL check and confirm that the official table counts sum to 32,752. Inspect the
   account table for the generated `user_id`, required hash and unique email.
   Review the generated-ID list for the seven Phase II resources and the new
   account table.

   ```bash
   psql -X -w -v ON_ERROR_STOP=1 --dbname='service=trackstack-render' \
     -f SQL/phase3_user_accounts.sql
   DATABASE_URL='service=trackstack-render' python -m ETL validate --schema projectfall2026
   psql -X -w -v ON_ERROR_STOP=1 --dbname='service=trackstack-render' \
     -c '\d projectfall2026.user_account' \
     -c "SELECT table_name, column_name FROM information_schema.columns
         WHERE table_schema = 'projectfall2026' AND is_identity = 'YES'
         ORDER BY table_name;"
   ```

4. Deploy the API with `DATABASE_URL` pointing to the migrated database and a
   `TRACKSTACK_SESSION_SECRET` of at least 32 bytes configured in Render. Deploy Streamlit with
   `TRACKSTACK_API_URL` pointing to the live API. Verify signup persistence,
   login, and the map and analytics views through the cloud frontend. Record the
   commit, migration and validation results, URLs, and redeploy rehearsal in #41.
   For an API rollback, redeploy the last working revision and retain the
   additive account table. Use a fresh database as the target for backup
   restoration if database recovery is required.

On December 3, 2026, a custom-format export of `car-tracking` (PostgreSQL 17.11,
PostGIS 3.6.2) was restored to a disposable database. The restore matched the
counts and fingerprints of all 11 production tracking tables. The two extra
road rows with IDs 4087 and 4088 existed before the rollout. Excluding them from
the disposable copy allowed the ETL validator to confirm all 32,752 official
records, including IDs and geometry.

The account migration passed on the restored copy and was then applied to
Render. The 11 production tracking tables matched their pre-migration
fingerprints. A signup through the live frontend persisted an account and
allowed login. The [cloud run log](phase3_acceptance_checklist.md#cloud-run-log)
records the deployed API and frontend checks.

# Database changelog

## Phase III · User accounts (#32)

`SQL/phase3_user_accounts.sql` adds `projectfall2026.user_account` with a generated
`user_id`, a unique normalized `email`, and a salted `password_hash`. It leaves the
11 tracking tables and all existing data, IDs and geometry untouched. The migration
can be reapplied without clearing registered accounts.

Apply it after `SQL/phase2_schema_and_ids.sql` has established the project schema.
To apply it to a disposable local database that already has the Phase II schema:

```bash
psql "$DATABASE_URL" -X -v ON_ERROR_STOP=1 -f SQL/phase3_user_accounts.sql
```

### Handler integration (#35)

- Import `UserDAO` and `DuplicateEmailError` from `backend.dao.user`.
- `create_user(email=..., password=...)` returns `{"user_id": ..., "email": ...}`.
  It raises `DuplicateEmailError` for a normalized email already in use and
  `ValueError` for invalid input. Catch the duplicate exception first.
- `authenticate_user(email=..., password=...)` returns the same fields for valid
  credentials. A missing account, wrong password or invalid input returns `None`.
- Email identifiers use ASCII, are trimmed and lowercased, and can be up to 254
  characters. Passwords use 1–1024 characters at the storage layer and preserve
  spaces and case. The handler owns the signup policy and HTTP responses.
- Storage uses PBKDF2-HMAC-SHA256 with 600,000 iterations and an independent random
  salt per account. The DAO keeps passwords and hashes out of returned records.

## Phase III · Spatial and tracking reads (#33 and #34)

- #33 selects the latest recorded ping per vehicle, breaking timestamp ties by
  greatest `ping_id`, before applying the bounding box. Parking polygons and
  road lines match when they intersect the box, including its boundary.
- #34 groups recorded timestamps by UTC date and counts the pings on each date.
  Breadcrumbs use the existing vehicle ping and trip reads. They sort pings by
  `(ts, ping_id)` and include the IDs of same-vehicle trips whose intervals
  contain each ping timestamp.

These are read-only changes on the Phase II tables. The user account table is
the Phase III schema migration to apply on Render.

## Render database rollout (#41)

Run from the repository root in a Bash shell with PostgreSQL 17 client tools
and the Python dependencies installed. Use the direct external connection
settings from the Render database dashboard. Configure a private libpq service
named `trackstack-render` with its host, port, database, user and `sslmode=require`.
Configure `trackstack-restore` for an empty, disposable local PostgreSQL 17
database with PostGIS available. Keep passwords in a private libpq password
file outside the repository. [Render database connections](https://render.com/docs/postgresql-creating-connecting) · [PostgreSQL service file](https://www.postgresql.org/docs/17/libpq-pgservice.html) · [PostgreSQL password file](https://www.postgresql.org/docs/17/libpq-pgpass.html)

1. Verify the Render target and establish the dataset baseline. The ETL
   validator compares the 11 official tables against the Parquet data, including
   IDs and geometry. It uses temporary tables and takes locks, so run it during
   a quiet period. If the validator reports a difference, inspect the affected
   rows in the backup against the official data before applying the migration.
   Record pre-existing differences separately from the migration results.

   ```bash
   psql -X -w --dbname='service=trackstack-render' -c '\conninfo'
   DATABASE_URL='service=trackstack-render' python -m ETL validate --schema projectfall2026
   ```

2. Save a custom-format backup in a private directory outside Git. List the
   archive, verify that the restore service points to your disposable local
   database, then restore it and rehearse the migration there. A successful
   restore followed by ETL validation checks the backup's data as well as the
   migration. [Render backup guidance](https://render.com/docs/postgresql-backups)

   ```bash
   umask 077
   backup_dir="$HOME/.local/share/trackstack-backups"
   mkdir -p "$backup_dir"
   backup="$backup_dir/trackstack-before-phase3-$(date -u +%Y%m%dT%H%M%SZ).dump"
   pg_dump -w --dbname='service=trackstack-render' --format=custom --file="$backup"
   pg_restore --list "$backup" > "$backup.list"
   psql -X -w --dbname='service=trackstack-restore' -c '\conninfo'
   pg_restore -w --dbname='service=trackstack-restore' --single-transaction \
     --no-owner --no-privileges "$backup"
   psql -X -w -v ON_ERROR_STOP=1 --dbname='service=trackstack-restore' \
     -f SQL/phase3_user_accounts.sql
   DATABASE_URL='service=trackstack-restore' python -m ETL validate --schema projectfall2026
   ```

3. After the rehearsal passes, apply the same migration to Render. Repeat the
   ETL check and confirm that the official table counts sum to 32,752. Inspect the
   account table for the generated `user_id`, required hash and unique email.
   Review the generated-ID list for the seven Phase II resources and the new
   account table.

   ```bash
   psql -X -w -v ON_ERROR_STOP=1 --dbname='service=trackstack-render' \
     -f SQL/phase3_user_accounts.sql
   DATABASE_URL='service=trackstack-render' python -m ETL validate --schema projectfall2026
   psql -X -w -v ON_ERROR_STOP=1 --dbname='service=trackstack-render' \
     -c '\d projectfall2026.user_account' \
     -c "SELECT table_name, column_name FROM information_schema.columns
         WHERE table_schema = 'projectfall2026' AND is_identity = 'YES'
         ORDER BY table_name;"
   ```

4. Deploy the API with `DATABASE_URL` pointing to the migrated database and a
   `TRACKSTACK_SESSION_SECRET` of at least 32 bytes configured in Render. Deploy Streamlit with
   `TRACKSTACK_API_URL` pointing to the live API. Verify signup persistence,
   login, and the map and analytics views through the cloud frontend. Record the
   commit, migration and validation results, URLs, and redeploy rehearsal in #41.
   For an API rollback, redeploy the last working revision and retain the
   additive account table. Use a fresh database as the target for backup
   restoration if database recovery is required.

On December 3, 2026, a custom-format export of `car-tracking` (PostgreSQL 17.11,
PostGIS 3.6.2) was restored to a disposable database. The restore matched the
counts and fingerprints of all 11 production tracking tables. The two extra
road rows with IDs 4087 and 4088 existed before the rollout. Excluding them from
the disposable copy allowed the ETL validator to confirm all 32,752 official
records, including IDs and geometry.

The account migration passed on the restored copy and was then applied to
Render. The 11 production tracking tables matched their pre-migration
fingerprints. A signup through the live frontend persisted an account and
allowed login. The [cloud run log](phase3_acceptance_checklist.md#cloud-run-log)
records the deployed API and frontend checks.

## Render data cleanup (2026-12-03)

Removed road segments 4087 (`NET Road 718E1436`) and 4088 (`NET Road 20833E48`).
They were not part of the Phase I dataset and were added through the public API
in November 2026. Both rows were backed up first. The 4,086 official road
segments are unchanged.
