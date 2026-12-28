# Requirement coverage

| Assignment requirement | Implementation | Verification |
|---|---|---|
| Ten visits, three technicians, four waiting customers | Mock dataset in `Store.seed` | Shared batch and database readback |
| Confirmation, cancellation and rescheduling menu | Calling agent | Required cases and interactive CLI |
| Save all responses, wrong key and no answer | `call_responses` | Automated assertions |
| Problem, landmark and preferred slot | Validated `Details` schema | English/Hindi model checks |
| Hindi or English free text | Offline extractor and Gemini adapter | Bilingual live results |
| Schedule tomorrow's visits | Transactional decision agent | PostgreSQL schedule query |
| Fill released slots from waiting list | Compatible priority selection | Cancellation and rescheduling tests |
| Unclear or urgent cases go to a human | Persistent LangGraph interrupt | Handoff, restart and resume tests |
| One-line decision reasons | Schedule and conversation audit | Eight scenario results |
| LangGraph state and conditional routing | Three agent nodes and human handoff | Compiled graph and tests |
| LangChain calls, prompts and structured output | Gemini structured output and Pydantic validation | Live model checks |
| RAG from authored FAQ and price list | Source-bound retrieval | Known-answer and unknown-answer tests |
| One successful and one failed LangSmith trace | Trace generation and remote readback | `trace-verification.json` and redacted successful/failed exports |
| PostgreSQL data, schema and query | Relational booking tables | Real database tests |
| MongoDB transcripts, extraction and decisions | Idempotent documents and handoff query | Real database readback |
| Prevent double booking | Unique technician/date/slot constraint | Concurrent-allocation tests |
| Eight required scenarios | `data/cases.json` | All eight pass offline and with Gemini |
| Ten JSONL training examples | `data/training.jsonl` | Count and schema validation |
| README and setup instructions | Repository README | Local and GitHub Actions installation |
| Three-minute demo | `demo/walkthrough.mp4` | 180-second encoded duration |
| Flow diagram and integration page | `docs/flow.svg`, `docs/integration-design.pdf` | Included artifacts |

The platform APIs and webhooks are an integration design. Text simulation is the implemented transport. No model training is required or performed.
