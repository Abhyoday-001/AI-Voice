# Voice AI Agent

[![Tests](https://github.com/Abhyoday-001/AI-Voice/actions/workflows/tests.yml/badge.svg)](https://github.com/Abhyoday-001/AI-Voice/actions/workflows/tests.yml)

A repair-visit confirmation agent built with LangGraph, LangChain, Gemini, PostgreSQL and MongoDB. It processes ten booked visits, three technicians and four waiting customers using mock data and the text simulation permitted by the assignment.

The workflow confirms, cancels or reschedules a visit, extracts Hindi or English details, answers questions from a small FAQ, and produces a technician schedule. Ambiguous, urgent and unsupported requests go to a human.

## Setup

Requires Python 3.11+ and Docker. macOS and Linux are supported. Windows users can use WSL.

```bash
git clone https://github.com/Abhyoday-001/AI-Voice.git
cd AI-Voice
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install --no-build-isolation --no-deps -e .
cp .env.example .env
```

The default offline mode runs without API keys. To enable Gemini and LangSmith, run

```bash
python -m shramii setup-keys --provider gemini
```

The prompts save `GEMINI_API_KEY`, `LANGSMITH_API_KEY`, the model and the LangSmith endpoint in the ignored `.env` file. Keys are entered through hidden Terminal prompts. The tested model is `gemini-3.5-flash-lite`. Use the endpoint for your LangSmith region, such as `https://api.smith.langchain.com` or `https://aws.api.smith.langchain.com`.

## Run

```bash
python -m shramii call --interactive --visit v01
```

Choose `1` to confirm, `2` to cancel or `3` to reschedule. An example confirmation reply is

```text
Fridge is not cooling; near Metro Gate; 09:00-11:00
```

To execute all eight required cases and a shared ten-visit batch

```bash
python -m shramii demo
python scripts/build_demo.py
```

Open `demo/index.html` to inspect the conversations, extracted JSON, decisions and schedule. This dashboard displays the saved offline scenario results. The live Gemini results are stored separately in `artifacts/live-api-check.json` and `artifacts/services-live-readback.json`.

## Tests

```bash
python -m pytest -q
```

Without database services, 49 tests pass and four integration tests are skipped. To run the full suite

```bash
docker compose -p shramii-assignment up -d --wait

LANGSMITH_TRACING=false \
TEST_POSTGRES_DSN=postgresql://shramii:local_demo_only@localhost:55432/shramii \
TEST_MONGO_URI=mongodb://localhost:57017 \
python -m pytest -q
```

The full suite has **53 passing tests**, including all eight required scenarios, concurrent booking requests, duplicate responses, checkpoint recovery, stale human decisions and database integrity. GitHub Actions runs these tests with PostgreSQL and MongoDB.

To verify the live model and traces

```bash
python -m shramii check-apis --live
python -m shramii trace-demo
python scripts/service_demo.py --model gemini
```

These commands consume provider quota. The failed trace deliberately injects a timeout and verifies human handoff.

## Design

The calling agent records every response, including wrong keys and no answer. The detail agent collects the problem, landmark and preferred time window. The decision agent applies consent and safety rules, checks capacity and fills released slots from compatible waiting customers. LangGraph connects the agents with conditional routes and a persistent human-review interrupt.

**PostgreSQL** stores customers, visits, technicians, waiting-list entries, call responses and the schedule. Relational constraints and transactions keep bookings consistent. `UNIQUE (technician_id, service_date, slot)` prevents double booking. Allocation and waiting-list backfill commit together. A decision ledger makes committed operations replayable.

**MongoDB** stores nested transcripts, extracted JSON and decision logs. Documents are upserted by request ID. A SQL outbox retains undelivered documents and allows retry if MongoDB is unavailable.

Only assignments with `dispatch_ready=1` are dispatched. Unconfirmed or unclear bookings retain a hold. Service dates use `Asia/Kolkata` and four fixed two-hour windows.

The authored FAQ and price list are in `data/faq.json`. Answers include the retrieved source ID. Unknown questions, including diagnosis-dependent repair costs, are handed to a human.

## Database examples

Create a fresh demonstration dataset

```bash
LANGSMITH_TRACING=false python scripts/service_demo.py
```

The command prints its PostgreSQL schema and MongoDB database names. It also generates directly executable queries

```bash
docker compose -p shramii-assignment exec -T postgres \
  psql -U shramii -d shramii < artifacts/demo-schedule.sql

docker compose -p shramii-assignment exec -T mongo \
  mongosh --quiet < artifacts/demo-human-cases.js
```

Each run creates a separate dataset for tomorrow and preserves previous runs. The initial data contains ten visits, three technicians and four waiting customers. The demonstrated batch yields four dispatch-ready visits and four human-review documents with no duplicate slots or pending audit writes.

## Deliverables

| Deliverable | Location |
|---|---|
| Three-minute demo | [Shramii Demo.mp4](demo/Shramii%20Demo.mp4) |
| Agent flow | [docs/flow.svg](docs/flow.svg) |
| Integration design | [docs/integration-design.pdf](docs/integration-design.pdf) |
| Architecture | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Requirement coverage | [docs/CHECKLIST.md](docs/CHECKLIST.md) |
| Eight test-case results | [artifacts/test-cases.md](artifacts/test-cases.md) |
| Validation results | [docs/VALIDATION.md](docs/VALIDATION.md) |
| LangSmith traces | [Successful export](artifacts/traces/successful.json), [failed export](artifacts/traces/failed.json), [details](docs/TRACES.md) |
| PostgreSQL schema and schedule query | [sql/schema.sql](sql/schema.sql), [sql/tomorrow_schedule.sql](sql/tomorrow_schedule.sql) |
| MongoDB document example | [artifacts/saved-document.json](artifacts/saved-document.json) |
| Ten training examples | [data/training.jsonl](data/training.jsonl) |

## Assumptions and limitations

This implementation uses text simulation. The existing-platform integration is a design document, as requested. Waiting customers are treated as preconfirmed, and all technicians can handle the supported appliance types. Travel time and parts availability are outside the schedule model.

Offline extraction uses deterministic patterns through a LangChain fake-model chain. Live extraction uses Gemini structured output and validates that problem and landmark text comes from the customer reply. The real model was tested on the provided cases and bilingual examples. The optional OpenAI adapter has not been evaluated.

Checkpoints and workflow locking are local. A deployed service would need authenticated operators, shared execution state, database access controls and operational monitoring. Audit enqueue is a separate checkpointed step after allocation, with replay covering an interruption between them.
