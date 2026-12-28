// Run with: mongosh mongodb://localhost:57017/shramii sql/human_cases.js
// Only mock data; schema lives in agent_runs documents.
printjson(db.agent_runs.find(
  {"decision.human_handoff": true},
  {request_id:1, visit_id:1, extracted_json:1, decision:1, transcript:1}
).toArray());
