# PostgreSQL schema

One table for each kind of data that `backend/memory/` saves as JSON today.
Vectors stay in Qdrant, and RAG files stay in `backend/rag/`.

| Table | Replaces | Holds |
|---|---|---|
| `facts` | `store.json` | Things Jarvis remembers about me |
| `expenses` | `finance.json` | Logged spending |
| `goals` | `growth.json` | Goals |
| `journal_entries` | `growth.json` | Progress notes |
| `reminders` | `reminders.json` | Reminders |

## Where it runs

| `ENV` | Database |
|---|---|
| anything else | Postgres in Docker on this machine |
| `Prod` | Neon |

The code reads one setting, `DATABASE_URL`, from `backend/.env`. Never commit it.

```bash
# Dev
DATABASE_URL=postgresql://jarvis:jarvis@localhost:5432/jarvis

# Prod: copy the connection string from the Neon dashboard
DATABASE_URL=postgresql://<user>:<password>@<host>/<database>?sslmode=require
```

## Tables

```sql
CREATE TABLE IF NOT EXISTS facts (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fact       TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS expenses (
    id         TEXT PRIMARY KEY,
    amount     NUMERIC(12, 2) NOT NULL,
    category   TEXT NOT NULL,
    note       TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS goals (
    id          TEXT PRIMARY KEY,
    text        TEXT NOT NULL,
    target_date TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS journal_entries (
    id         TEXT PRIMARY KEY,
    note       TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS reminders (
    id         TEXT PRIMARY KEY,
    text       TEXT NOT NULL,
    due        TIMESTAMPTZ,
    done       BOOLEAN NOT NULL DEFAULT false,
    notified   BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

## Why it looks like this

- **`TEXT` ids:** the stores already create short 8-character ids. The agent has to
  repeat them back, as `complete_reminder` does, and short ids are easier to copy correctly.
- **`NUMERIC` for money:** decimals stay exact, which `float` can't guarantee.
- **`UNIQUE` on `facts.fact`:** this replaces the `if fact not in facts` check in `store.py`.
- **`target_date` as `TEXT`:** the JSON store accepts any string, so this keeps that behaviour.
- **`due` as `TIMESTAMPTZ`:** due reminders are found by comparing times, so `due` must be
  a real time. A value Postgres can't read as a time is rejected when it's saved.
