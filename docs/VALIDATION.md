# Validation results

The complete verification ran on 28 December 2026 with Python 3.14.2, Gemini `gemini-3.5-flash-lite`, PostgreSQL 16 and MongoDB 7. GitHub Actions also passed on Python 3.12 and Linux.

| Check | Result | Evidence |
|---|---|---|
| Full automated suite | 53 passed, zero failures and skips | `artifacts/pytest-submission.xml` |
| Required scenarios | 8/8 passed | `artifacts/test-cases.json` |
| Shared ten-visit batch | Passed | `artifacts/batch.json` |
| PostgreSQL and MongoDB | Actual write/query/readback passed | `artifacts/services-readback.json` |
| Gemini English and Hindi | Both passed | `artifacts/live-api-check.json` |
| Gemini with both databases | All scenarios and confirmations passed | `artifacts/services-live-readback.json` |
| Successful LangSmith trace | Uploaded and verified | `artifacts/trace-verification.json` |
| Intentional failed LangSmith trace | Error and safe handoff verified | `artifacts/trace-verification.json` |
| Slot integrity | Zero duplicates | Constraint and concurrency tests |
| Document delivery | Zero pending outbox records | Database readback |
| Recovery | Checkpoint restart, operation replay and stale-decision checks passed | Automated tests |

Both database batches produced ten call responses, ten scheduled reservations, four dispatch-ready visits and four human-review documents. Cancelled slots were filled by two eligible waiting customers. The six remaining reservations were held and excluded from dispatch.

## Reproduce

```bash
docker compose -p shramii-assignment up -d --wait
python scripts/final_check.py --services --live
```

The machine-readable report is `artifacts/final-check.json`. External checks require API credentials and consume provider quota. The verification command exits with failure if any requested check fails.

Offline tests establish the application's deterministic rules. The live samples verify the selected model on the supplied scenarios and bilingual examples. They do not establish accuracy for arbitrary customer language.

The LangSmith SDK version in the lockfile emits deprecation warnings for `read_run` and `get_run_url`, with migration required before their announced removal on 15 February 2027. Current remote verification passes.

The submission adds a trace-export redaction test. The latest full suite has 53 passing tests. The earlier complete live verification report retains its original 52-test count and timestamp.
