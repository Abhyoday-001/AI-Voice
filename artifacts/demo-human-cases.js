const demo = db.getSiblingDB("demo_20261228_160240_90969e");
printjson(demo.agent_runs.find({"decision.human_handoff":true}).toArray());
