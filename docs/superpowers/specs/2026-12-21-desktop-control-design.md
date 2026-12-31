# Desktop control ("Skydive-style" screen agent) — design

## Intent and why

OpenJarvis's pillar 4 ("hands-free control") is currently empty — the `camera/`
directory doesn't even exist anymore. Separately, the user wants to talk to
OpenJarvis while it operates the desktop live: tell it to do something
("search Nike for running shoes"), watch it act, and redirect it mid-task
("actually pick the blue ones") or stop it, by voice or by just touching the
mouse/keyboard themselves.

This folds two earlier ideas into one capability:
- The original ask: steer a running task (originally scoped to web search)
  while talking to it.
- The later ask: do this the way OpenAI's Skydive does — see the whole
  screen, not just a browser tab, and act on any app.

This is not pillar 4 (camera gestures) — it's a new capability: a
voice-and-screen-driven desktop agent.

## Goals

- Talk to OpenJarvis, have it see the screen, and have it click/type/scroll
  to complete a task across any macOS app (not just a browser tab).
- Redirect it mid-task by voice without having to restart the task.
- Stop it immediately and completely — by voice, by a HUD control, or just
  by touching the mouse/keyboard yourself — with no risk of it finishing
  "one more action" after stop.
- Gate anything consequential (payments, deleting, submitting, password
  fields) on an explicit confirmation, independent of whatever the model
  itself believes is safe.

## Non-goals

- True continuous video streaming to the model (what OpenAI markets Skydive
  as). No one has shown this working reliably yet — even the most-watched
  open clone of this idea ([freefall](https://github.com/walidboulanouar/freefall))
  ships that as an unproven "Live (preview)" mode and defaults to a fast
  turn-based loop instead. We build the turn-based loop.
- Windows/Linux support. Mac-only, matching the rest of this project.
- Camera gesture control (pillar 4 proper) — unrelated capability, not touched here.

## Anti-goals (this is a failure even if it "works")

- The agent takes an action after the user said "stop."
- The agent clicks a payment/submit/password-field target without a
  confirmation step actually happening.
- "Is this risky?" is decided by the model's own say-so rather than by
  inspecting what's actually under the cursor.

## Constraints

- **macOS permissions**: Accessibility (for clicking/typing and for reading
  UI element info) and Screen Recording (for capture) are granted to the
  specific launching binary, not to "OpenJarvis" as a concept. Whichever
  process launches this (terminal conda env vs. a LaunchAgent-run process)
  is the one that needs the grant — this has to be decided before testing,
  not discovered by trial and error.
- **New data-leaves-the-machine exception**: screen frames go to whatever
  cloud vision model runs this (`gpt-6-luna`, since `ENV=Prod` is already the
  precedent for cloud exceptions). This needs to be named explicitly in
  CLAUDE.md's "Key design decisions" local-first section, the same way the
  voice pipeline's cloud dependency already is.
- **Existing Safety Levels table** (Safe/Medium/High/Forbidden) doesn't
  cover arbitrary screen control. This design extends that table with a
  concrete signal for "High," rather than inventing a second, parallel risk
  model, per CLAUDE.md's explicit instruction on this point.
- **Agent rule**: per CLAUDE.md, this must be built as a LangGraph
  `create_agent` with `@tool` functions (`screenshot`, `click`, `type`,
  `scroll`), never a raw loop calling the LLM directly. For voice-triggered
  runs, it runs as a Pipecat background function.
- **Vision-grounding accuracy is unverified.** The user confirmed
  `gpt-6-luna` can see images; that's a different skill from clicking the
  right pixel. This gates the whole approach — see Milestone 0 below.
- **The confirmation gate does not exist yet.** CLAUDE.md lists it as
  Phase 3, "Next," not built. This design is that primitive's first real
  implementation, not a feature layered on top of an existing one — every
  other High-risk tool (`create_draft`, `create_event`) is still unguarded
  today. Treat the confirmation mechanism built here as shared
  infrastructure other tools will eventually adopt, not a one-off.
- **Routing is single-hop today** (`START → classify → one agent → END`);
  the multi-hop supervisor is also Phase 3, not started. This agent cannot
  wait for that. See "How this fits the current graph" below.
- **Model/ENV convention is broken deliberately.** Every other agent
  switches Ollama↔`gpt-6-luna` on `ENV`. This agent always uses
  `gpt-6-luna`, in dev too — no local model here can do pixel-grounded
  vision yet. This is a named exception, not an oversight.

## Approaches considered

**A — Literal desktop control** (chosen): screenshot loop → vision-capable
LLM proposes actions → OS-level actuation executes them → repeat. Full
desktop scope, any app.

**B — Steerable background browser task**: keep the existing cascaded voice
pipeline, wire `browser-use` (already installed, has `add_new_task`/`pause`/
`resume` primitives built in) as a cancellable background function scoped to
web pages only.

The user picked A. B is not wasted: A still needs the same "steerable,
cancellable background task" mechanism B would have used
(`cancel_on_interruption=False` + message injection for steering), so that
piece of B's design carries over into A's voice integration. B's limitation
that made A the right pick: B only ever controls a browser tab, never
Finder, System Settings, or any native app — which is specifically what the
user wants.

## Decided

These are the calls already made in conversation, each recorded here as
either the user's decision or mine, with the reason:

- **HITL granularity** (user's decision): confirm the whole task once,
  up front, before it starts. Do not re-confirm every action. Re-confirm
  only for actions flagged elevated-risk.
- **What makes an action elevated-risk** (my call, informed by checking
  both OpenAI's own computer-use docs and freefall's actual source): not
  the model's self-report. Before executing a `click` or `type`, inspect
  the real target via the macOS Accessibility API
  (`AXUIElementCopyElementAtPosition`) to get its role and label — a
  `AXSecureTextField`, or a button titled containing buy/pay/submit/send/
  delete, is elevated-risk; everything else isn't. This extends the
  existing Safety Levels "High" tier with a concrete detection signal
  instead of inventing a parallel one. OpenAI's own sample code for its
  computer-use tool does the equivalent: an app-defined `allowed(action)`
  gate checked right before execution, re-verified at execution time
  because "the page may have changed after approval" — not a model-reported
  flag.
- **Stop semantics** (user confirmed): stop means stop immediately between
  actions, never "finish this one click first." Implemented as a kill
  flag (not a thread/process kill) checked by the action-dispatch loop
  before every single action — same pattern as freefall's
  `KillSwitch.stopped`. Three independent paths can set it: voice "stop,"
  a HUD stop control, and — new, adopted from freefall — detecting that the
  user has touched their own mouse or keyboard while the agent is running,
  via a listen-only Quartz input tap. Touching your own input devices is
  itself a stop signal, not just a courtesy pause.
- **"Real-time" means turn-based, not streaming video** (established via
  research, not assumed): screenshot → model streams its planned actions as
  tokens arrive → each action is dispatched as soon as its line finishes
  streaming (not waiting for the full response) → the elevated-risk gate
  check runs concurrently with the model still generating the rest of its
  output, blocking only the one flagged action → wait for the screen to
  settle → next frame. This is what OpenAI's documented computer-use API
  loop and freefall's actual (non-marketing) implementation both do.
- **Actuation/capture library** (my call): `pyautogui` + `mss`, not a
  rewrite onto native Quartz/ScreenCaptureKit the way freefall's native Mac
  app does it. Reason: this is a Python-first codebase (per the Agent rule),
  `pyautogui` already requires `pyobjc` as its macOS backend so there's no
  real native-vs-wrapper tradeoff being given up, and it matches the
  existing blocking-library-wrapped-in-`asyncio.to_thread` convention
  already used in `tools/browser.py`. The one exception: the input-tap-based
  stop detection above does use `pyobjc`'s Quartz directly (listen-only
  `CGEventTap`), since that's a monitoring primitive `pyautogui` doesn't
  expose — this is additive, not a second actuation path.
- **Runaway-loop cap** (user's decision): `max_turns: 6` per task, matching
  freefall's default. Checked, not a cost ceiling — at `gpt-6-luna`'s
  published rate ($0.10/1M input, $0.50/1M output), a single task costs on
  the order of fractions of a cent to a few cents even without this cap; the
  real risk this guards against is a confused agent looping unattended, not
  spend.
- **Known coordinate gotcha** (confirmed, not assumed): screenshots come
  back at physical pixel resolution; `pyautogui`'s click coordinates are in
  logical points. The Retina scale factor must be computed once and applied
  consistently, mirroring the exact warning in OpenAI's own docs about
  downscaled-screenshot coordinate remapping.

## How this fits the current graph (my call)

This agent runs as **one node** in the existing single-hop graph — from
Laya's perspective it's just another agent Laya can route to, same as
Calendar or Weather. It does not require the Phase 3 multi-hop supervisor.
The screenshot→act→repeat loop and the risk gate all happen *inside* that
one agent's own `create_agent` ReAct loop, the same way Calendar can already
call `list_events` then `create_event` in one turn without crossing agent
boundaries.

Steering while it runs is **not** borrowed from Pipecat's internal
streaming mechanism — that stays scoped to `backend/voice/`, per CLAUDE.md.
Instead:
- For a voice-triggered run, `backend/voice/` invokes this LangGraph agent
  as a background function (`cancel_on_interruption=False`, same mechanism
  already identified for Option B), and a new instruction becomes a new
  message appended to that agent's running state between its tool calls.
- For a text-triggered run, the same append happens directly on the
  LangGraph thread state.
Both paths land on the same primitive: inject a message into the running
agent between actions. Pipecat's mechanism and LangGraph's thread state are
two different transports for that one idea, not two different ideas.

This agent must call `record_call`/emit Langfuse traces like every other
agent — CLAUDE.md already documents one metrics blind spot (`classify`
never recorded); a new node must not repeat it.

## Tool signatures (my call, per CLAUDE.md's existing tool template)

```python
@tool(description="Capture the current screen and return it for the model to see.")
async def take_screenshot() -> str: ...   # returns a reference/path, not raw bytes, per "return a string the model can read"

@tool(description="Click at the given screen coordinates. Runs the Accessibility-based risk check first; returns a confirmation request instead of clicking if the target is elevated-risk.")
async def click_at(x: int, y: int) -> str: ...

@tool(description="Type the given text at the current input focus. Runs the same risk check as click_at for secure/password fields.")
async def type_text(text: str) -> str: ...

@tool(description="Scroll the screen in the given direction by an amount.")
async def scroll(direction: str, amount: int) -> str: ...
```

Exact risk-check wiring and the confirmation-request return shape are left
to the builder, per the Accessibility-lookup item below.

## What's left to the builder

- **Milestone 0 (go/no-go gate, must run before anything else is built):**
  a small spike — a handful of real screenshots, ask `gpt-6-luna` to return
  the coordinates of a named on-screen element, score the hit rate after
  Retina scaling. If it's poor, pixel-click targeting is the wrong approach
  and this design needs to shift to accessibility-tree-based element
  targeting instead of raw coordinates. This is explicitly a gate, not a
  formality — do not proceed past it on an assumption.
- Exact `@tool` function signatures for `screenshot`/`click`/`type`/`scroll`,
  matching the existing tool conventions in `backend/tools/`.
- Where this agent lives in the 11-agent roster: a new agent, or an
  extension of an existing one (routing implications either way, given
  Laya's single-hop routing).
- The exact Accessibility-API lookup code
  (`AXUIElementCopyElementAtPosition` and role/title inspection) and its
  risk-rule list (which roles/titles count as elevated-risk).
- Deciding which process (terminal vs. LaunchAgent-run conda python) is the
  one that requests and holds the Accessibility/Screen Recording grants,
  and documenting that choice.
- The exact confirmation UX/copy: a voice readback with a specific confirm
  phrase was suggested in conversation (e.g. "About to click 'Place order,'
  total €129 — say 'confirm order'") but not finalized; whether the HUD
  also shows a parallel confirm control is undecided.
- Wiring the steering mechanism: injecting new user messages into the
  running agent's state between turns (the `cancel_on_interruption=False` +
  `LLMMessagesAppendFrame` mechanism identified earlier), and the
  CLAUDE.md local-first exception entry for this feature's cloud vision
  dependency.
