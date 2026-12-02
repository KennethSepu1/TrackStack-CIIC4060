BEGIN;

CREATE TABLE IF NOT EXISTS projectfall2026.user_account (
    user_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email text NOT NULL,
    password_hash text NOT NULL CHECK (password_hash <> ''),
    CONSTRAINT user_account_email_unique UNIQUE (email),
    CONSTRAINT user_account_email_normalized CHECK (
        email = lower(btrim(email)) AND char_length(email) BETWEEN 3 AND 254
    )
);

COMMIT;
