# Port the OpenJarvis HUD from Tauri to Rune

I want to rebuild the OpenJarvis desktop frontend as a native app using **Rune**, a
pre-release GPU-rendered UI framework written in Rust: https://github.com/anomalyco/rune

Today the frontend is `frontend/` — Tauri v2 + Vite + vanilla TypeScript rendering an
"Iron Man HUD" inside a webview. I want the same HUD rendered natively by Rune instead
of a webview.

## Ground rules for this port

- **Build it alongside, not on top.** Create a new crate at `frontend-rune/`. Do not
  delete, move, or modify anything in `frontend/` — the Tauri app must keep running
  unchanged while the Rune port is in progress. It is the reference implementation and
  the thing I compare screenshots against.
- **The backend is fixed.** You are porting the UI only. Do not change anything in
  `backend/`. If the port needs a backend change, stop and tell me instead of making it.
- **Rune replaces the webview, which means it replaces the entire JS layer.** There is no
  DOM, no `fetch`, no `localStorage`, no npm packages, and no `@tauri-apps/*` plugins. Every
  browser or Tauri capability the current HUD relies on needs a Rust equivalent or an
  explicit "this doesn't port yet." See the capability inventory below — do that first.

## Before writing any code

1. Clone or browse the Rune repo (default branch: `dev`).
2. Read, in this order: `README.md`, `AGENTS.md`, the `rune` crate's README inside
   `crates/`, and the `rune-kit` component reference.
3. Study `examples/hello` closely. It is the canonical starting point. Also skim the other
   projects in `examples/` for patterns this port will need — scrolling lists, text input,
   async/streaming state updates, and grid or panel layout in particular.
4. Find out how Rune's headless mode works: rendering screenshots to PNG, dumping the
   element tree, and sending scripted input. Note the exact commands or APIs — the whole
   verification loop below depends on them.
5. Also read our side before porting: `frontend/index.html` (the full HUD structure),
   `frontend/src/main.ts` (all behaviour), `frontend/src/styles.css` (the visual language),
   and `CLAUDE.md` for how the frontend fits the rest of the system.

## Step 1 — capability inventory (do this before any UI work)

The current HUD depends on these. For each one, find out what Rune offers, what needs a
plain Rust crate, and what has no path yet. Write the findings to
`frontend-rune/PORTING.md` as a table — capability, current implementation, Rune/Rust
approach, status — and show it to me **before** you start building the UI.

| What the HUD does today | How it does it now |
|---|---|
| Streams chat replies from `POST /chat` | `fetch` + `ReadableStream` reader, SSE-style `data:` lines |
| Polls `/system`, `/today`, `/reminders/due` | `fetch` on 3s / 60s / timer intervals |
| Renders assistant replies as Markdown with code highlighting | `marked` + `highlight.js` |
| Desktop notifications for due reminders | `@tauri-apps/plugin-notification` |
| "Import a file" picker | `@tauri-apps/plugin-dialog` |
| Confirm-on-close guard | `@tauri-apps/api/window` `onCloseRequested` |
| Persists the Recent Activity list across restarts | `localStorage` |
| Voice call via the Pipecat bot on `:7860/api/offer` | `@pipecat-ai/client-js` + WebRTC in the webview |
| Keyboard shortcuts: Enter, Ctrl+M, Ctrl+L, Esc | DOM `keydown` listener |

Two of these I expect to be genuinely hard, so call them early rather than silently
dropping them:

- **Voice (Pipecat/WebRTC).** The browser transport cannot come along. If there is no
  practical native WebRTC path, scope the MIC button in this port down to a visual
  state-only control that is clearly marked unimplemented, and say so in `PORTING.md`.
  Do not fake a working call.
- **Markdown rendering.** Use a Rust crate (e.g. `pulldown-cmark`) to turn Markdown into
  Rune elements. If rich rendering is too much for a first pass, render plain text and
  note the gap — do not dump raw Markdown source into the UI and call it done.

Then build in this order so I get something runnable early: static shell and layout →
system stats polling → chat with streaming → everything else. Confirm each stage with the
verification loop before moving on.

## What to build

A single window, titled `J.A.R.V.I.S.`, roughly 860×660, resizable. Dark HUD aesthetic:
near-black background, cyan/amber accents, monospace type, thin bracket corners on panels.
Match the feel of `frontend/src/styles.css` — read it, don't guess. Smooth transitions, no
layout jump when streaming text arrives.

**Left sidebar (fixed):** brand mark + "J.A.R.V.I.S." wordmark, a vertical nav list of 12
sections (Dashboard, Chat, Today, Email, Weather, News, Music, Files, Knowledge, Reminders,
Growth, Finance), a spacer, a "TEST CALL" toggle button, and a "DAMIANOS INDUSTRIES"
footer. Clicking a nav item scrolls or switches to that card and marks itself active.

**Main panel:** a top bar with a live ticking clock (time + date) and three status dots
(the third reflects mic state); a hero block with the brand mark, title, and the subtitle
"Just A Rather Very Intelligent System"; then a scrollable card grid:

- **System** (wide) — CPU and RAM as labelled progress bars with percentage readouts and a
  RAM detail line, refreshed every 3s from `GET /system`.
- **Today's Things** — a list of time + title entries from `GET /today`, refreshed every
  60s; empty state "Nothing left for today."; an "Ask Jarvis" button that sends a preset
  prompt into the chat.
- **Nine agent cards** — Email, Weather, News, Music, Files, Knowledge, Reminders, Growth,
  Finance. Each has an icon, title, a badge that lights when that agent was the last one
  to answer, an empty-state line, and a button that sends a preset prompt. The preset
  prompts are in `frontend/index.html` as `data-prompt` attributes — reuse them verbatim.
- **Shortcuts** — a static key reference: Enter = Send, Ctrl+M = Mic, Ctrl+L = Clear,
  Esc = Cancel.
- **Recent Activity** (wide) — the last few agent replies as "agent · summary · time ago",
  persisted across restarts, empty state "No activity yet."
- **Conversation** (wide) — the message log. User and Jarvis messages are visually
  distinct, Jarvis messages carry a "JARVIS" label, the in-flight reply shows a typing
  indicator, and the log auto-scrolls to the newest message.

**Bottom:** an offline banner that appears when the backend is unreachable, then the input
row — a `>_` prompt symbol, a `+` import button, a text input ("Enter command..."), a MIC
toggle, and SEND. Below that a footer: "DAMIANOS INDUSTRIES" · a live status line
(`SYSTEM ONLINE` / `PROCESSING...` / `BACKEND OFFLINE`) · a version string.

Skip the mobile-only pieces — the sidebar drawer, backdrop, and bottom tab bar exist only
for narrow browser widths and are not needed in a native window.

## Backend contract — preserve exactly

All endpoints are on `http://localhost:8000`:

- `GET /system` → CPU/RAM stats
- `GET /today` → `[{ time, title }]`
- `GET /reminders/due` → `[{ text }]`
- `POST /chat` with `{ messages: [{role, content}], session_id }` → a stream of SSE-style
  blocks separated by `\n\n`, each line prefixed `data: ` with a JSON payload:
  - `{ type: "status", content }` → uppercase it into the footer status line
  - `{ type: "tool", content, agent? }` → show as the in-flight reply text
  - `{ type: "text", content, agent? }` → the **full reply so far**, not a delta; replace
    the in-flight message body with it
  - `{ type: "done", agent? }` → commit the reply to history, status back to
    `SYSTEM ONLINE`, record it in Recent Activity under `agent`

`type: "text"` carrying the cumulative reply rather than an increment is easy to get wrong
— appending instead of replacing will duplicate text on screen. Malformed chunks are
skipped silently. Any request failure is a soft failure: show the offline banner and the
`BACKEND OFFLINE` status, never crash or block the UI. Keep chat history client-side and
roll back the user's turn if the request fails, as the current app does.

## Setup rules

- Start `frontend-rune/` by copying the structure of `examples/hello`.
- Add Rune as a git dependency pinned to a specific commit (`rev`) on the `dev` branch.
  Never use a floating branch reference. `dev` is never rewritten, so pinning to a rev is
  safe. Record the rev in `PORTING.md`.
- Use `rune-kit` components where they exist instead of rebuilding them by hand.
- Follow Rune's architecture: a `view` function that takes app state and returns an `El`
  tree, with press handlers updating state. Add accessibility roles/labels and keys to
  interactive elements.
- Keep network and polling work off the UI thread and feed the view through state updates,
  so a slow or dead backend never freezes the window.
- The framework is pre-release. If an API in the docs doesn't match the code, trust the
  code in the pinned rev and tell me about the mismatch.

## Verify your own work (required)

After each meaningful change:

1. Build the app.
2. Run it headless and render a screenshot to PNG. Look at the screenshot and check it
   matches the spec above.
3. Dump the element tree and confirm the structure, labels and roles are what you expect.
4. Use scripted input to exercise the main interactions, then screenshot again to confirm
   state actually changed: click a nav item, click an agent card's preset-prompt button,
   type into the input and send, toggle MIC, trigger Ctrl+L to clear.
5. Exercise the backend paths both ways — with the backend running (`cd backend &&
   uvicorn main:app --reload`) and with it stopped, so you can see both a real streamed
   reply and the offline banner. Screenshot both.
6. If something looks wrong, fix it and repeat. Don't hand the work back to me until the
   screenshots show the intended result.

Don't tell me a stage is working on the strength of a clean build. A compiling Rune app
that renders a blank window is the failure mode I care about catching, and only the
screenshot and the element-tree dump can catch it.

## When you're done

Give me:

- how to run the Rune app, and confirmation `frontend/` still runs unchanged
- the pinned Rune rev you used
- the final screenshots, side by side with the current Tauri HUD where it helps
- `frontend-rune/PORTING.md`, finished: the capability table with final statuses, and an
  explicit list of what did not make it over and why
- any Rune bugs or doc gaps you hit, written up well enough that I can file them upstream
  as issues (the project doesn't accept PRs)
