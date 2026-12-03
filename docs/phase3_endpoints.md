# Phase III API

All paths below are under `/api/v1`. The [Phase II endpoints](phase2_endpoints.md) keep their existing contracts and access rules. The API's `/docs` describes the new operations.

## Authentication

| Method and path | Request | Success | Common errors |
| --- | --- | --- | --- |
| `POST /auth/signup` | `{ "email": "student@example.org", "password": "example password" }` | `201` with `user_id` and normalized `email` | `400` for invalid input, `409` for duplicate email |
| `POST /auth/login` | Same fields as signup | `200` with `access_token`, `token_type`, `expires_at`, and `user` (`user_id`, `email`) | `400` for invalid JSON/body fields, `401` for incorrect credentials |
| `GET /auth/session` | `Authorization: Bearer <access_token>` | `200` with `user_id` and `email` | `401` for a missing, invalid, or expired token |

Set `TRACKSTACK_SESSION_SECRET` on the API service to a randomly generated secret of at least 32 bytes. Use the same value across API instances and use HTTPS in deployment. Login and session verification return `503` if the key is missing or too short. Keep the key on the API service.

Store the token in the individual Streamlit session, verify it with `GET /auth/session` before displaying protected pages, and send it with requests to the Phase III data endpoints. Clear the session's token and any protected data when the user signs out or when the API returns `401`. Logout discards the token from the client. The signed token expires one hour after issuance.
