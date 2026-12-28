# Integration design — existing booking platform

**Design only:** the APIs and webhook receiver below are proposed interfaces, not deployed endpoints. The assignment requests no integration code.

```mermaid
flowchart LR
 B[Booking platform] -->|GET visits?date=tomorrow| Q[Confirmation job + queue]
 Q --> A[LangGraph agents]
 T[Consented telephony / text gateway] -->|POST signed call-events| Q
 A -->|transaction + UNIQUE slot| P[(PostgreSQL)]
 P -->|outbox worker| M[(MongoDB)]
 A -->|interrupt / resume| H[Authenticated operator console]
 P -->|schedule.changed webhook| B
 A --> L[LangSmith, mock or redacted payloads]
```

| Contract | Proposed behaviour |
|---|---|
| `GET /visits?date=YYYY-MM-DD` | Fetch eligible booked visits, locale and customer consent version. |
| `POST /confirmation-runs` | Enqueue a run with an idempotency key; return `202` and run ID. |
| `POST /webhooks/call-events` | Validate provider signature and timestamp; deduplicate event ID; persist before acknowledge. |
| `GET /schedule?date=...` | Return only dispatch-ready rows grouped by technician. |
| `POST /handoffs/{id}/resolve` | Authenticated operator, reason, verified details, desired slot and hazard clearance. Recheck capacity. |
| `schedule.changed` / `customer.opted_out` | Outbox delivery with event ID/version; receiver rejects duplicate or stale events. |

**Tables:** PostgreSQL `customers`, `visits`, `technicians`, `waiting_list`, `call_responses`, `schedule`, `decision_results`, `outbox`. Foreign keys preserve relationships; unique `(technician_id, service_date, slot)` prevents double booking. MongoDB `agent_runs` stores transcript, extracted JSON, decision and operator resolution by request ID. SQL is the booking authority.

**Failure handling:** timeouts use bounded retries then human handoff; no answer retains a non-dispatchable hold. Model/schema failures never invent details. SQL transaction failure rolls back allocation. Mongo failure keeps a pending outbox event for retry. Process restart resumes a persisted graph checkpoint. Dead-letter exhausted events and alert an operator. Reconcile stale holds and partially audited runs. Validate consent again before any real call. Use TLS, least-privilege service accounts, authenticated operator actions, secret storage and a retention/redaction policy before production. Store UTC event timestamps and compute service dates in IST.

**Demo boundary:** local CLI and text transport; real SQL/Mongo adapters; no live telephony, production HTTP service or webhook receiver. The existing booking platform is not modified.
