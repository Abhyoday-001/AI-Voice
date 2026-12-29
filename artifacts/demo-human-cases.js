const demo = db.getSiblingDB("demo_20261229_060656_13db4a");
printjson(demo.agent_runs.find({"decision.human_handoff":true}).toArray());
