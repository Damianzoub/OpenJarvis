# Give OpenJarvis push notifications with ntfy

I want Jarvis to be able to reach me on my phone. Right now a reminder only surfaces if
the desktop app happens to be open and in front of me, which means I miss things. I want
to add **ntfy**, a pub-sub notification service — HTTP POST to a topic, push lands on a
subscribed device: https://github.com/binwiederhier/ntfy

## The shift I'm asking for

Delivery today is **client-pull**: `frontend/src/main.ts` polls `GET /reminders/due` on a
timer and fires a local desktop notification via `@tauri-apps/plugin-notification`. App
closed, laptop asleep, me away from the desk — notification never happens.

With ntfy it becomes **server-push**: the backend publishes to an ntfy topic, and my phone
gets it whether or not any frontend is running. That is the point of the change. Do not
implement this as "the frontend also posts to ntfy" — that keeps the dependency on the
app being open and defeats the whole exercise.

## Read before you build

1. The ntfy repo and docs: start with `docs/publish/` (publishing, headers, priorities,
   action buttons), `docs/subscribe/api/` (streaming and the `?poll=1` form you'll verify
   with), `docs/install/` and `docs/config/` (self-hosting, `server.yml`), and the
   access-control / auth docs (users, tokens, ACLs on topics).
2. Our side: `backend/memory/reminders_store.py`, `backend/routes/reminders.py`,
   `backend/sync/worker.py`, `backend/main.py` (the `lifespan` function), and the reminder
   handling in `frontend/src/main.ts`. Also `SKILLS.md` for how backend tools are
   registered, and `CLAUDE.md` for the overall architecture.

## Correctness constraint — read this before touching anything

`get_due_reminders()` in `backend/memory/reminders_store.py` **mutates state as a side
effect of being read**. It selects reminders where `notified == False`, then flips
`notified = True` on all of them and commits, before returning. It is a destructive
read — a queue pop, not a query.

So if you add an ntfy publisher that also polls `/reminders/due`, you get two consumers
racing over one queue: whichever polls first consumes the reminder and the other never
sees it. I'd get some reminders on my phone, some on the desktop, at random, and no
reliable way to tell which. Adding a second caller to that function as-is is the single
most likely way to get this wrong.

Fix the ownership rather than working around it:

- Exactly one component owns "mark this reminder as notified," and it should be the
  server-side publisher, since that is now the thing responsible for delivery.
- Separate the query from the mutation — a read-only "what is due" used by anything that
  just wants to display, and an explicit "mark notified" the publisher calls after a
  publish **succeeds**. Not before: a reminder must not be silently consumed because ntfy
  was unreachable for one tick.
- Decide and tell me what the desktop app should do once the backend owns delivery. My
  preference is that the HUD keeps *showing* due reminders but stops firing its own local
  notification, so I don't get the same reminder twice on the same machine. If you think
  otherwise, make the case.

## Build it

**Where it runs.** `backend/sync/worker.py` already has a `while True` loop on a 30s sleep,
started from `lifespan` in `main.py` via `asyncio.create_task(start_background_tasks())`.
Put the publisher there alongside `sync_recent_emails()` / `sync_today_events()`. Do not
add APScheduler, a cron entry, or a second event loop — the scheduler exists.

**Config.** Everything through `backend/.env`, read the same way the existing keys are,
with new entries added to `backend/.env.example`: the server base URL (so I can point at
ntfy.sh or my own box without a code change), the topic, auth credentials or token, and a
kill switch that disables publishing entirely. If the config is absent or incomplete,
publishing is skipped quietly and the rest of the sync loop runs untouched — same
failure posture as the existing sync tasks.

**v1 — due reminders.** One push per due reminder: the reminder text as the body, a clear
title, `X-Priority` 4 (`high`) so it actually breaks through, and a tag for the icon.
Verify header and field names against the publish docs — both the `X-Title` / `X-Priority`
/ `X-Tags` header form and the JSON form (`POST /` with `topic`, `message`, `title`,
`priority`, `tags`, `actions`) work; pick one and say why.

**v2 — a tool so Jarvis can push on its own.** Add a notification tool under
`backend/tools/` following the existing plugin pattern (subclass `ToolPlugin`, the registry
auto-discovers it on restart — see `SKILLS.md`). Then the agent can reach me unprompted:
a long browser-use run finishing while I'm away is the case I actually want.

**v3 — action buttons, only if the networking is honest.** ntfy supports `http` actions, so
a push could carry "Done" and "Snooze" buttons that call back into the backend — and
`complete_reminder()` already exists in the store to serve the first one. But the HTTP call
originates from my **phone**, which means the backend has to be reachable from my phone.
`backend/main.py` currently runs CORS `allow_origins=["*"]` with no auth on these routes.

Do not tell me to port-forward FastAPI to the internet. If you build this, build it over
something private — Tailscale or equivalent on my LAN — and if any new write endpoint is
reachable beyond localhost it carries its own auth check. If you think the exposure isn't
worth it for two buttons, say so and stop at v2; that's a legitimate answer.

## Security — don't gloss over this

On public ntfy.sh, **the topic name is the only secret**. Anyone who knows or guesses it
can read every reminder I get and publish fake ones. My reminders, calendar titles and
email subjects are exactly the content I don't want on a guessable public topic.

So: no human-readable topic like `jarvis-reminders`. Either a long random topic name, or
self-hosted with auth and a topic ACL, which is what I'd prefer — read the access-control
docs and set up a user with publish rights plus a deny-by-default ACL. Give me both
options with the tradeoff and a recommendation. Credentials live in `.env`, never in code,
and `.env` stays gitignored — check that it currently is.

## Verify your own work (required)

Don't report this working on the strength of a 200 from ntfy. A successful publish to the
wrong topic, or to a topic nothing is subscribed to, returns 200 and delivers nothing.

1. Publish by hand first with `curl`, before wiring any code, and confirm it arrives on my
   phone. If this doesn't work, nothing downstream will.
2. Assert delivery programmatically by subscribing with `?poll=1` and checking the message
   is actually in the topic with the title, priority and tags you intended — that's your
   test hook, and it works without a phone in the loop.
3. Insert a reminder with a past due date, let the worker tick, and confirm exactly **one**
   push arrives.
4. Then confirm `notified` was set and a second tick sends **nothing**. Restart the backend
   and confirm still nothing — no duplicate storm on boot.
5. Break it on purpose: point the base URL at a dead host and confirm the sync loop keeps
   running, the other sync tasks are unaffected, and the reminder is **not** consumed —
   it should still fire once ntfy is reachable again. This is the test I care most about,
   because a dropped reminder is invisible and I'd never know it happened.
6. Run with the config absent and confirm the backend boots and behaves exactly as it does
   today.
7. Confirm the HUD still renders due reminders correctly, and no longer double-notifies.

## When you're done

Give me:

- the config to put in `.env`, and whether you recommend ntfy.sh or self-hosted, with why
- the exact `curl` command to publish a test push myself
- what changed in the reminder flow — specifically who now owns the `notified` flag, and
  what the frontend does instead
- how far you got (v1 / v2 / v3) and what you deliberately left out
- the pinned ntfy server version if self-hosted, and the `server.yml` you used
- results for each of the seven checks above, especially the ntfy-down case
- anything in the ntfy docs that didn't match its actual behaviour
