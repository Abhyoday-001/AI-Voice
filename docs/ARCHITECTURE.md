# Agent flow and invariants

```mermaid
flowchart TD
    INPUT[Mock key + Hindi or English reply] --> CALL[Calling agent: consent gate, menu, record every response]
    CALL -->|confirm / reschedule / text| DETAIL[Detail agent: LangChain prompt + validated JSON]
    CALL -->|cancel / opt-out / no answer / wrong key| DECIDE
    DETAIL -->|question| FAQ[Retrieve authored FAQ and price list]
    FAQ --> DECIDE[Decision agent: safety + capacity + one-line reason]
    DETAIL --> DECIDE
    DECIDE --> SQL[(PostgreSQL: transactional allocation + unique slot)]
    SQL --> AUDIT[Save document via retryable outbox]
    AUDIT --> MONGO[(MongoDB: transcript, JSON, decision)]
    AUDIT -->|clear| END[Return final decision]
    AUDIT -->|urgent / unclear / unknown / full| HUMAN[Persistent LangGraph interrupt]
    HUMAN -->|operator resolution| CHECK[Validate details, hazard clearance, capacity]
    CHECK --> SQL
```

A standalone rendered diagram is available in [flow.svg](flow.svg). The exact compiled graph is generated in `artifacts/flow.mmd`. The diagram above expands storage and retrieval responsibilities within its nodes.

## State

`call`: validated immutable input and idempotency key. `transcript`: prompts, customer input and grounded replies. `details`: Pydantic JSON. `rag`: answer, source IDs and handoff flag. `decision`: status, reason, waiting-list replacement and handoff flag. `error`: sanitized exception category. `human_resolution`: operator action and note.

## Decision order

1. Persist opt-out and suppress future outbound contact.
2. Urgent hazard goes to human review, never automatic dispatch.
3. Extraction failure goes to human review with original slot held.
4. Latest cancellation overrides the earlier confirmation key.
5. Unsupported FAQ question goes to human review.
6. Invalid/no response holds once, then escalates at the second attempt.
7. Missing problem, landmark, precise slot or intent goes to human review.
8. Confirm only if an atomic allocation succeeds; otherwise retain a hold.

For overlapping opt-out and hazard wording the contact restriction is persisted and the slot is released, while an internal urgent handoff still pauses the graph. The human must respect the no-call restriction. This small demo does not implement a separate emergency ticket channel.

## Assumptions

- Four fixed, non-overlapping two-hour windows; one appointment per technician/window.
- Rescheduling means another window **tomorrow**. Another date needs human clarification.
- All three mock technicians can repair the supported appliance types.
- Waiting customers are already confirmed and ready; optional slot constraints are respected.
- Future calls are represented by CLI input, not telephony or an automatic job.
- Workflows run sequentially per request ID. Concurrent different-visit allocation is tested. A local file lock serializes executions sharing a runtime, and a SQL decision ledger preserves scheduling results across replay. Distributed multi-host ordering remains deployment work.
- Durable local checkpoint files survive process restarts. Multi-host checkpoint storage and operator authentication are production integration work.

## Files worth reading

| Module | Responsibility |
|---|---|
| `models.py` | Pydantic input and output contracts |
| `extraction.py` | Prompt, fake model baseline, hosted model adapter, conservative guards |
| `rag.py` | Small FAQ retrieval and cited answers |
| `graph.py` | Three agents, routing, interrupts and resume validation |
| `storage.py` | SQL allocation, waiting-list policy, document outbox |
| `cli.py` | Interactive entry points, reproducible demo, trace upload |
| `tests/` | Required scenarios, durability, races and real database tests |

## References used for implementation

- [LangGraph interrupts and resume](https://docs.langchain.com/oss/python/langgraph/interrupts)
- [LangChain structured model output](https://reference.langchain.com/python/langchain-core/language_models/chat_models/BaseChatModel/with_structured_output)
- [LangSmith conditional tracing](https://docs.langchain.com/langsmith/conditional-tracing)

Installed package versions are recorded in `requirements.lock`; API references can evolve.

## Final recovery safeguards

`decision_results` stores an input fingerprint and committed result by operation ID in the same allocation transaction. A replay returns the saved result and rejects mismatched input. Human resumes also verify that no newer customer response exists. The local workflow lock protects checkpoints and duplicate calls sharing the runtime.
