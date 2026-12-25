-- Короткие адреса живут в Shlink. Здесь только то, чего он не умеет: текст, пароль, «стереть после открытия».
CREATE TABLE notes (
    id          text PRIMARY KEY,             -- длинный случайный: на /t/<id> ведёт короткий адрес из Shlink
    code        text NOT NULL,                -- этот короткий адрес
    kind        text NOT NULL CHECK (kind IN ('url', 'text')),
    body        bytea NOT NULL,               -- с паролем хранится зашифрованным
    salt        bytea,                        -- есть только у защищённых паролем
    once        boolean NOT NULL DEFAULT false,
    expires_at  timestamptz                   -- NULL: постоянная
);
CREATE INDEX notes_expires ON notes (expires_at) WHERE expires_at IS NOT NULL;

CREATE TABLE sessions (
    token_hash  bytea PRIMARY KEY,
    created_at  timestamptz NOT NULL DEFAULT now(),
    expires_at  timestamptz NOT NULL
);
