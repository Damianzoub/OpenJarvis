<div align="center">
  <img src="./OpenJarvis.png" alt="OpenJarvis" width="180" />

  # OpenJarvis

  **An open-source, local-first AI assistant with multi-agent orchestration,
  persistent memory and real-time voice.**

  ![Status: Alpha](https://img.shields.io/badge/status-alpha-orange)
  ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab)
  ![LangGraph](https://img.shields.io/badge/agents-LangGraph-1c3c3c)
  ![Rust](https://img.shields.io/badge/desktop-Rust-b7410e)
  ![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)

  [Overview](#overview) ·
  [Architecture](#architecture) ·
  [Getting Started](#getting-started) ·
  [Evaluation](#evaluation--benchmarks) ·
  [Security](#security--reliability) ·
  [Roadmap](#project-status--roadmap)

  <img src="./docs/images/hud-demo.png" alt="The OpenJarvis desktop app: agent tiles, today's calendar, recent activity and a conversation" width="900" />
</div>

---

## Overview

OpenJarvis is a personal assistant that runs on your own machine. A local
classifier routes each request to one of eleven specialised agents, which act on
your calendar, email, files, notes, finances, reminders and music. It remembers
what you tell it across conversations, and you can talk to it as well as type.

I started it to learn agent orchestration hands-on, and to build the assistant I
actually wanted: one you speak to, that knows your context, and that eventually
reaches out to you when something needs a decision.

## Capabilities

| Request | Agent | What it does |
|---|---|---|
| "What's on my calendar tomorrow?" | Calendar | Lists and creates Google Calendar events |
| "Draft a reply to the email from Anna" | Email | Reads Gmail and creates drafts. It has no send tool |
| "Remind me to call the bank at 5" | Reminders | Adds, lists and completes reminders |
| "I spent €12 on lunch" | Finance | Logs expenses, summarises budget, fetches market quotes and news |
| "What do my notes say about the thesis?" | Knowledge | Answers from your own documents (retrieval-augmented generation) |
| "Find my CV and read it" | Filesystem | Searches and reads files, opens applications |
| "Next track" | Music | Controls playback and volume |
| "Weather in Athens?" | Weather | Current conditions and forecast |
| "Today's headlines?" | News | Fetches news |
| "I want to run 5k by March" | Growth | Tracks goals and progress |
| Small talk, simple questions | General | Answers directly, no tools |

All of these also work by voice through the desktop app's **MIC** button.

## Key Features

- **Classifier-based routing.** Requests are routed by
  [Laya](https://huggingface.co/convaiinnovations/laya), a local non-autoregressive
  decision model, instead of an LLM prompt. It returns a typed choice, so routing
  can never fail on an unparseable answer.
- **Provider-agnostic models.** Choose any tool-capable Ollama model on your
  machine, or bring an API key for OpenAI, Anthropic, Google Gemini, Groq, Mistral,
  Moonshot (Kimi), Alibaba (Qwen), OpenRouter or any OpenAI-compatible server. A
  candidate model is test-called before it replaces the current one.
- **Two-tier memory.** The current conversation lives in Redis; durable facts,
  reminders, expenses and goals live in PostgreSQL.
- **Hybrid retrieval.** Dense and BM25 search over your documents in Qdrant, followed
  by reranking.
- **Real-time voice.** A Pipecat pipeline with the same eleven agents as
  conversation nodes that can hand off to each other mid-call.
- **Observability and evaluation.** Langfuse tracing, per-call metrics, a retrieval
  regression gate, and a five-metric RAG evaluation with DeepEval.
- **Native desktop app.** Written in Rust, with no embedded browser.

<div align="center">
  <img src="./docs/images/hud-settings.png" alt="Model settings: a model on this Mac, or a provider with an API key" width="540" />
</div>

## Architecture

```mermaid
flowchart TB
    subgraph Presentation
        HUD[Desktop app · Rust]
    end

    subgraph API["API · FastAPI"]
        CHAT["/chat · SSE stream"]
        SETTINGS["/settings/llm"]
        VOICE["Voice bot · Pipecat · WebRTC"]
    end

    subgraph Orchestration
        LAYA{"Laya router"}
        GRAPH["LangGraph StateGraph · 11 agents"]
        FLOWS["Pipecat Flows · 11 agent nodes"]
    end

    subgraph Execution
        TOOLS["Tools"]
        LLM["Chat model · make_llm()"]
    end

    subgraph Local["Local services"]
        OLLAMA["Ollama"]
        PG[("PostgreSQL · long memory")]
        REDIS[("Redis · conversation")]
        QDRANT[("Qdrant · documents")]
    end

    subgraph Cloud["Cloud services"]
        PROVIDERS["Model APIs · OpenAI, Anthropic, Gemini…"]
        SPEECH["Deepgram STT · Cartesia TTS"]
        GOOGLE["Gmail · Google Calendar"]
        WEB["Weather · news · markets"]
        LANGFUSE["Langfuse"]
    end

    HUD -- text --> CHAT
    HUD -- audio --> VOICE
    HUD --> SETTINGS
    CHAT --> LAYA --> GRAPH
    CHAT --> REDIS
    CHAT -. traces .-> LANGFUSE
    VOICE --> FLOWS
    VOICE --> SPEECH
    FLOWS --> PROVIDERS
    GRAPH --> LLM
    GRAPH --> TOOLS
    FLOWS --> TOOLS
    LLM --> OLLAMA
    LLM --> PROVIDERS
    TOOLS --> PG
    TOOLS --> QDRANT
    TOOLS --> GOOGLE
    TOOLS --> WEB

    classDef cloud fill:#1f2937,stroke:#f59e0b,color:#f9fafb
    classDef local fill:#0f172a,stroke:#38bdf8,color:#f9fafb
    class PROVIDERS,SPEECH,GOOGLE,WEB,LANGFUSE cloud
    class OLLAMA,PG,REDIS,QDRANT local
```

### Request lifecycle (text)

1. The desktop app sends the message and a `session_id` to `/chat`.
2. The backend loads the last 40 messages of that session from Redis and prepends
   every stored fact about the user from PostgreSQL.
3. The `classify` node asks Laya which agent should handle the message.
4. The selected agent runs a ReAct loop (`create_agent`): the model may call its
   tools several times before it answers.
5. Tokens stream back as server-sent events, tagged with the agent's name.
6. Afterwards the turn is saved to Redis, a background call to the local Ollama
   model extracts new facts into PostgreSQL, and the request is traced in Langfuse
   and recorded in `observability/calls.jsonl`.

### Model routing

Laya scores the eleven agent labels in a tournament: groups of four compete, and
the winners compete again, so no single decision sees more than four options. The
model is loaded once at startup (about 4.6 s, including Apple-GPU warmup); warm
decisions take 120–300 ms on an Apple M4 with 24 GB. Routing is single-hop: one
request goes to exactly one agent.

### Tool execution

Tools are plain async Python functions decorated with LangChain's `@tool`, each
returning text the model can read. Agents list their tools explicitly; there is no
plugin registry. Some inputs are validated with Guardrails AI before execution
(email addresses, calendar dates, file paths). See
[Security & Reliability](#security--reliability) for what is and isn't enforced.

### Memory

| | Conversation memory | Long-term memory |
|---|---|---|
| Store | Redis, key `session:<id>` | PostgreSQL (SQLAlchemy 2) |
| Holds | Last 40 messages | Facts, reminders, expenses, goals, journal entries |
| Lifetime | Expires 1 hour after the last message | Until deleted |

Facts are extracted after each turn and all of them are added to the next
request; there is no relevance filtering yet.

### Retrieval pipeline

Documents in `backend/rag/personal_info/` (Markdown, text, PDF, Word, HTML) are
chunked with structure awareness, embedded with `nomic-embed-text` through Ollama,
and stored in Qdrant. Queries combine dense and BM25 retrieval, rerank the results,
and pass the top chunks to the Knowledge agent.

### Voice pipeline

The voice bot is a separate process. Speech goes from the desktop app over WebRTC
to Deepgram (speech to text), then to `gpt-6-luna` running as Pipecat Flows nodes,
then to Cartesia (text to speech) and back. Agents hand the call to each other
through one `switch_agent` function. Unlike text, voice does not use Laya or Redis,
and it does not yet share memory with typed conversations.

### Observability

Every chat request is traced in Langfuse. Prompts are fetched from Langfuse with a
local fallback, so the app still runs if Langfuse is unreachable. Each model call is
also appended to `observability/calls.jsonl`; `python observability/metrics.py`
reports latency percentiles per agent.

## Technology Stack

| Layer | Technology | Responsibility |
|---|---|---|
| Desktop app | Rust, Rune UI | Chat, agent tiles, settings, voice call control |
| API | FastAPI, Pydantic v2 | Streaming chat, settings, system stats, reminders |
| Orchestration | LangGraph, LangChain | Agent graph, ReAct loops, tool calling |
| Routing | Laya (421M parameters) | Picks the agent for each request |
| Models | Ollama, `init_chat_model` | Local models, or any supported provider |
| Voice | Pipecat, Pipecat Flows | Real-time audio pipeline and agent handoff |
| Speech | Deepgram, Cartesia | Speech to text, text to speech |
| Vectors | Qdrant, LlamaIndex | Document storage, hybrid retrieval |
| Long-term memory | PostgreSQL 17, SQLAlchemy, Alembic | Facts, reminders, expenses, goals |
| Conversation memory | Redis | Recent messages per session |
| Credentials | macOS Keychain (`keyring`) | API keys entered in Settings |
| Observability | Langfuse | Traces, hosted prompts |
| Evaluation | DeepEval, pytest | RAG metrics, unit tests |

## Design Decisions

| Decision | Reason | Trade-off |
|---|---|---|
| Laya instead of an LLM router | A classifier returns a typed choice and cannot produce malformed output; warm latency is 120–300 ms, faster than the 300–900 ms of the LLM classification call it replaced | A fixed label set; adding an agent means rewriting criteria and re-measuring |
| LangGraph | Explicit graph state and routing with `Command(goto=…)`, and a standard ReAct agent per node | More structure than a single prompt loop |
| Redis and PostgreSQL together | Conversations are short-lived and hot; facts and records must persist and be queryable | Two services to run |
| Qdrant | Native hybrid search, runs locally in Docker | Another container; a full rebuild of the index is used at the current size |
| Rust for the desktop app | Native rendering with no embedded browser or Node toolchain | Fewer contributors know Rust; Windows is untested |
| Separate voice and text pipelines | Audio has to stream frame by frame, which LangGraph's request/response model does not do | Agents are defined twice (graph and Flows nodes); voice memory is not shared yet |

## Getting Started

### Requirements

- macOS on Apple Silicon (the only tested platform)
- Python 3.11, Rust (`rustup`), [Ollama](https://ollama.com)
- [Colima](https://github.com/abiosoft/colima) (or Docker Desktop) and Homebrew

### Install

```bash
git clone https://github.com/Damianzoub/OpenJarvis.git
cd OpenJarvis

python3.11 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
```

### Start the services

```bash
ollama pull qwen2.5:7b && ollama pull mistral && ollama pull nomic-embed-text
colima start
docker run -d --name qdrant -p 6333:6333 -v qdrant_storage:/qdrant/storage qdrant/qdrant
# Development-only credentials; change them for anything beyond your own machine.
docker run -d --name jarvis-postgres -p 5432:5432 \
  -e POSTGRES_USER=jarvis -e POSTGRES_PASSWORD=jarvis -e POSTGRES_DB=jarvis postgres:17
brew install redis && brew services start redis
```

### Configure and run

```bash
cd backend
cp .env.example .env                  # see Configuration below
mkdir -p rag/personal_info            # put the documents you want to search here
python -m rag.offline                 # build the document index
uvicorn main:app --reload             # API on http://127.0.0.1:8000
```

In a second terminal, the desktop app:

```bash
cd frontend-rune && cargo run --release
```

Open **Settings** in the sidebar to choose a model. The first Gmail or Calendar
request opens a Google sign-in. On first start, Laya is downloaded from Hugging Face.

### Run individual components

| Component | Command | Notes |
|---|---|---|
| API | `cd backend && uvicorn main:app --reload` | Port 8000 |
| Voice bot | `cd backend && python -m voice.main` | Port 7860; needs the three voice keys |
| Desktop app | `cd frontend-rune && cargo run --release` | Talks to port 8000 |
| Document index | `cd backend && python -m rag.offline` | Full rebuild |
| Metrics report | `cd backend && python observability/metrics.py` | Reads `calls.jsonl` |

### Configuration

Set in `backend/.env`. Model API keys can also be entered in Settings, where they
are stored in the macOS Keychain instead.

| Variable | Required | Purpose |
|---|---|---|
| `DATABASE_URL` | Yes | PostgreSQL, e.g. `postgresql+psycopg://jarvis:jarvis@localhost:5432/jarvis` |
| `ENV` | No | `Prod` makes `gpt-6-luna` the default model instead of local Ollama |
| `OPENAI_API_KEY` | For voice, or `ENV=Prod` | OpenAI |
| `DEEPGRAM_API_KEY` | For voice | Speech to text |
| `CARTESIA_API_KEY` | For voice | Text to speech |
| `NEWS_API_KEY` | For the News agent | News headlines |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | No | Tracing and hosted prompts |
| `OLLAMA_MODEL` | No | Local model for background fact extraction (`qwen2.5:7b`) |
| `ADMIN_PASSWORD` | No | Unlocks access to protected folders, see below |
| `DEVICE_TOKEN` | For ESP32 | Token for the device websocket |

### Troubleshooting

| Symptom | Fix |
|---|---|
| Backend fails at startup | Check that Colima, Qdrant, PostgreSQL and Redis are running |
| Knowledge agent finds nothing | Add documents to `backend/rag/personal_info/` and run `python -m rag.offline` |
| Port 8000 already in use | Another backend instance is running; stop it first |
| Gmail or Calendar fails with `invalid_grant` | The Google token expired; delete `backend/auth/token.json` and sign in again |
| Hugging Face returns 401 when loading Laya | A stale token in `~/.cache/huggingface/token`; set `HF_HUB_DISABLE_IMPLICIT_TOKEN=1` |
| Slow replies when switching agents | Ollama unloads models; set `OLLAMA_MAX_LOADED_MODELS=2` |

## Evaluation & Benchmarks

All numbers below were recorded on an Apple M4 with 24 GB of memory.

### Routing

| Strategy | Correct on 50 labelled requests |
|---|---|
| Flat decision over all 11 agents | 32 / 50 (64%) |
| Tournament in groups of 4, with rewritten criteria | 42 / 50 (84%) |

The tournament gained 20 percentage points. Two changes were made at once (the
tournament and sharper criteria for two agents) and were not measured separately.
Fifty requests is a small sample, and the labelled set and benchmark script are not
in the repository yet, so this result cannot be reproduced from a clone. Latency
per strategy was not recorded separately; warm routing decisions take 120–300 ms.

### Retrieval and answers

| Evaluation | What it measures | Latest result |
|---|---|---|
| `retrieval_gate.py` | Whether the expected passage is retrieved for known questions | 8 / 8 (gate: 90%) |
| `rag_evaluation.py` | Contextual recall and precision, faithfulness, answer relevancy, answer correctness (threshold 0.7, local `qwen2.5:7b` as judge) | Not published yet |

Both check facts from your own documents, so the questions live in
`evals/data/golden.json`, which is git-ignored. Copy
`evals/data/golden.example.json` to start. A public sample dataset is planned so
results can be reproduced from a clone.

### Model latency

From the 15 calls recorded so far in `calls.jsonl` with local `qwen2.5:7b`: median
7.0 s and 95th percentile 21.5 s per agent model call. This measures model time only,
not routing, tools or network, and the sample is small.

Not measured yet: end-to-end request latency and tool success rate.

### Running the checks

From the repository root:

```bash
(cd backend && pytest tests)                    # 80 unit tests, no services needed
python evals/evaluators/retrieval_gate.py       # exits 1 if retrieval regressed
pip install deepeval
python evals/evaluators/rag_evaluation.py       # needs Qdrant and Ollama
```

## Security & Reliability

### Implemented

| Safeguard | Detail |
|---|---|
| Protected folders | File tools refuse `~/.ssh`, `~/.aws`, `~/.gnupg`, `~/.docker`, `~/.config/gcloud` and `~/Library/Keychains`. Access needs `ADMIN_PASSWORD`, entered in a macOS dialog, and is logged |
| Email is draft-only | The Email agent can create drafts but has no tool to send |
| Input validation | Email addresses, calendar dates and file paths are validated before a tool runs |
| API key storage | Keys entered in Settings go to the macOS Keychain, never to a file or a response; error messages mask them |
| Settings endpoint | Rejects any request from a web page (requests with an `Origin` header) |
| Model switching | A new model is test-called with a tool before it is saved; a failure changes nothing |
| Conversation retention | Redis keeps the last 40 messages and expires them after 1 hour idle |
| Provider failures | A failed request is logged and the user sees "Something went wrong handling that"; prompts fall back to local copies if Langfuse is down |
| Secret scanning | gitleaks and pip-audit workflows exist (the CI pipeline is not running yet) |

### Not yet implemented

| Gap | Current behaviour |
|---|---|
| Human approval for side effects | `create_event` and `create_draft` run without confirmation. Calendar deletion asks the model to preview first, but this is not enforced in code |
| Authentication on `/chat` | The API listens on `127.0.0.1` only, but has no login and allows any browser origin, so a web page open on the same machine could call it |
| Prompt injection | Content the agents read (emails, web pages, news) is not isolated from instructions |
| Trace redaction | Langfuse, if configured, receives full conversation text |
| Long-term memory deletion | Facts are kept until deleted by hand; there is no tool to review or forget them |
| Timeouts and retries | Only the Settings model test has a timeout (90 s); agent and tool calls have no general timeout or retry policy |
| Misrouting | Routing is single-hop with no recovery; about 16% of requests in the labelled set went to the wrong agent, and the user has to rephrase |

## Project Status & Roadmap

| Area | Status | Notes |
|---|---|---|
| Agents, tools, routing, memory, RAG | Implemented | Used daily on the author's machine |
| Model choice in Settings | Implemented | Tested end-to-end with Ollama; other providers tested only with invalid keys |
| Voice | Experimental | Pipeline works; a full real-world call is not yet tested; cloud speech only |
| Desktop app | Implemented | macOS only |
| CI pipeline | In development | Workflows written, pipeline not running |
| Multi-step requests (supervisor) | Planned | One request can currently use one agent |
| Approval gate for side effects | Planned | Next on the list |
| Phone, ESP32 device | In development | ESP32 firmware written, not run on hardware |
| Proactive calls and notifications | Planned | Reminders exist; nothing pushes yet |
| Camera gesture control | Planned | |

### Compatibility

| | Status |
|---|---|
| macOS, Apple Silicon | Tested |
| macOS, Intel | Untested |
| Windows, Linux | Not supported yet |
| Ollama: `qwen2.5:7b`, `mistral` | Tested |
| OpenAI: `gpt-6-luna` | Tested as the `ENV=Prod` default and in voice |
| Anthropic, Gemini, Groq, Mistral, Kimi, Qwen, OpenRouter, custom | Implemented, not tested end-to-end |

## Privacy & Data Governance

- **Text conversations** stay on your machine when you use a local Ollama model.
  Ollama's `:cloud` models, marked "runs online" in Settings, do not. With an API
  key, conversations go to that provider.
- **Fact extraction** always uses the local Ollama model.
- **Voice** is sent to Deepgram, OpenAI and Cartesia. Local speech recognition and
  synthesis are planned.
- **Weather, news, Gmail, Calendar and market data** require internet access.
- **Langfuse**, if configured, receives traces of every conversation.
- **Stored data:** conversations in Redis for up to 1 hour; facts and records in
  PostgreSQL until deleted; documents and their embeddings in Qdrant.

## Contributing

Issues and pull requests are welcome. Useful areas:

- Building and testing the desktop app on Windows
- Local speech recognition and synthesis (Whisper, Kokoro or Piper)
- A supervisor node for multi-step requests
- Deduplicating extracted facts
- A public sample dataset for the evaluations

To add a tool, write an async function with `@tool(description=...)` in
`backend/tools/`, return a string, and add it to an agent's `tools=[...]`. The full
conventions are in [CLAUDE.md](CLAUDE.md#how-to-add-a-new-tool), and the agent
roster is in [agent.md](agent.md).

## License and acknowledgements

Licensed under [Apache 2.0](LICENSE).

This project is not affiliated with Stanford's
[OpenJarvis](https://github.com/open-jarvis/OpenJarvis), which shares the name.
