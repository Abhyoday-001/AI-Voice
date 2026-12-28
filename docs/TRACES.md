# LangSmith traces

One successful Gemini workflow and one intentionally failed workflow were uploaded to LangSmith and read back to verify their status. The verification summary is in `artifacts/trace-verification.json`.

| Trace | Expected behaviour |
|---|---|
| Successful | Customer confirms, Gemini extracts details, the visit is scheduled and the audit is saved. |
| Failed | An injected detail-extraction timeout is recorded, the original slot remains held and the workflow pauses for human review. |

Regenerate both traces with the configured account

```bash
python -m shramii trace-demo
```

The command writes run IDs and URLs to `artifacts/langsmith-traces.json`. This file is excluded from source control because its URLs point to private account runs. Viewing those runs requires LangSmith access. Share links can be supplied separately when reviewer access is arranged.

The failure is deliberate and demonstrates recovery. It is expected to appear as an error in LangSmith.
