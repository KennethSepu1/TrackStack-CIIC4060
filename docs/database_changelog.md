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

Run against the intended local connection. The Render rollout and backup are
tracked in #41.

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
