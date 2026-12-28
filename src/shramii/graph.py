import json
import sqlite3
import hashlib
from .locking import serialized
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import interrupt, Command
from langsmith import traceable
from .extraction import Extractor, rule_extract
from .models import CallInput, Details
from .rag import FAQ

MENU = "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
DETAIL_PROMPT = "Please describe the appliance problem, address landmark and preferred time slot. You can reply in Hindi or English."

class State(TypedDict, total=False):
    call: dict
    transcript: list[dict]
    details: dict
    decision: dict
    rag: dict
    error: str
    route: str
    human_resolution: dict

class Agent:
    def __init__(self, store, mode="offline"):
        self.store = store
        self.extractor = Extractor(mode)
        self.faq = FAQ()
        self.conn = sqlite3.connect(store.runtime / "checkpoints.sqlite", check_same_thread=False)
        self.saver = SqliteSaver(self.conn)
        graph = StateGraph(State)
        graph.add_node("calling_agent", self.calling)
        graph.add_node("detail_agent", self.details)
        graph.add_node("decision_agent", self.decision)
        graph.add_node("save_audit", self.save)
        graph.add_node("human_handoff", self.human)
        graph.add_node("save_resolution", self.save)
        graph.add_edge(START, "calling_agent")
        graph.add_conditional_edges("calling_agent", lambda s: s["route"], {"details": "detail_agent", "decision": "decision_agent"})
        graph.add_edge("detail_agent", "decision_agent")
        graph.add_edge("decision_agent", "save_audit")
        graph.add_conditional_edges("save_audit", lambda s: "human" if s["decision"]["human_handoff"] else "end", {"human": "human_handoff", "end": END})
        graph.add_edge("human_handoff", "save_resolution")
        graph.add_conditional_edges("save_resolution", lambda s: "human" if s["decision"]["human_handoff"] else "end", {"human": "human_handoff", "end": END})
        self.graph = graph.compile(checkpointer=self.saver)

    def calling(self, state):
        call = CallInput(**state["call"])
        visit = self.store.visit(call.visit_id)
        guard = rule_extract(call.reply, call.key)
        transcript = []
        if visit["do_not_call"]:
            outcome, message, route = "suppressed", "Outbound contact suppressed: customer has opted out.", "decision"
        else:
            transcript.append({"role": "agent", "text": MENU})
            if guard.intent == "opt_out":
                outcome, message, route = "opt_out", "Understood. We will not call you again.", "decision"
            elif call.key is None and not call.reply:
                outcome, message, route = "no_answer", "No answer. Keep the visit on hold for a bounded retry.", "decision"
            elif call.key not in {"1", "2", "3"} and not call.reply:
                outcome, message, route = "wrong_key", "That key is invalid. Please press 1, 2 or 3.", "decision"
            elif guard.intent == "cancel" and not guard.urgent:
                outcome, message, route = "cancel", "Your visit will be cancelled.", "decision"
            else:
                outcome, route = "details_requested", "details"
                message = {"1": "Thank you for confirming. ", "3": "Let's find a new visit time. "}.get(call.key, "") + DETAIL_PROMPT
            transcript.append({"role": "customer", "key": call.key, "text": call.reply, "outcome": outcome})
        transcript.append({"role": "agent", "text": message})
        self.store.save_call(call, outcome)
        return {"transcript": transcript, "route": route, "details": guard.model_dump()}

    @traceable(name="extract_repair_details", run_type="chain")
    def extract_details(self, text, key, inject_failure=False):
        if inject_failure:
            raise TimeoutError("Injected model timeout for the failure demonstration")
        return self.extractor.extract(text, key).model_dump()

    def details(self, state):
        call = state["call"]
        try:
            d = self.extract_details(call["reply"], call["key"], call["inject_failure"])
        except Exception as exc:
            # Store error category only, never provider headers or API secrets.
            return {"error": type(exc).__name__, "details": state["details"]}
        update = {"details": d}
        if d["question"]:
            update["rag"] = self.faq.ask(d["question"])
        return update

    def decision(self, state):
        call, d = state["call"], Details(**state["details"])
        visit = self.store.visit(call["visit_id"])
        if visit["do_not_call"] or d.intent == "opt_out":
            action, reason = "opted_out", "Customer requested no further calls; suppress contact and release the visit"
        elif d.urgent:
            action, reason = "human_review", "Urgent appliance hazard requires immediate human attention; do not dispatch automatically"
        elif state.get("error"):
            action, reason = "human_review", "Detail extraction failed; preserve the original hold for human review"
        elif d.intent == "cancel":
            action, reason = "cancelled", "Latest customer reply cancels the visit and releases the slot"
        elif state.get("rag", {}).get("handoff"):
            action, reason = "human_review", "FAQ cannot answer this question; a human must provide the information"
        elif state["route"] == "decision":
            attempts = self.store.rows("SELECT request_id FROM call_responses WHERE visit_id=?", (call["visit_id"],))
            action = "human_review" if len(attempts) >= 2 else "retry_pending"
            reason = "Retry limit reached; human follow-up required" if len(attempts) >= 2 else "No valid confirmation; hold the slot and request one manual retry"
        elif d.ambiguous or not all([d.appliance_problem, d.address_landmark, d.preferred_slot]) or d.intent == "unclear":
            action, reason = "human_review", "Details or preferred time are unclear; ask a human to clarify before dispatch"
        else:
            action, reason = "confirmed", "Clear details and a precise available slot permit confirmation"
        result = self.store.decide(call["visit_id"], action, reason, d.preferred_slot, operation_id=call["request_id"] + "-decision")
        if d.urgent and action == "opted_out":
            result["human_handoff"] = True
            result["reason"] += "; urgent issue also requires internal human review without outbound calling"
        messages = list(state["transcript"])
        if state.get("rag"):
            messages.append({"role": "agent", "text": state["rag"]["answer"], "sources": state["rag"]["sources"]})
        if d.urgent:
            messages.append({"role": "agent", "text": "Please stop using the appliance and keep away from it. I am flagging this for urgent human assistance."})
        messages.append({"role": "agent", "text": result["reason"]})
        return {"decision": result, "transcript": messages}

    def save(self, state):
        self.store.persist_document({"request_id": state["call"]["request_id"], "visit_id": state["call"]["visit_id"],
            "transcript": state["transcript"], "extracted_json": state["details"], "decision": state["decision"],
            "error": state.get("error"), "rag": state.get("rag"), "human_resolution": state.get("human_resolution"),
            "model_mode": self.extractor.mode})
        return {}

    def human(self, state):
        # No side effects before interrupt: LangGraph re-runs this node on resume.
        resolution = interrupt({"request_id": state["call"]["request_id"], "reason": state["decision"]["reason"],
            "urgent": state["details"]["urgent"], "allowed_actions": ["confirm", "cancel", "defer"],
            "required": "operator, note; confirm also requires details_verified, hazard_cleared if urgent, and slot"})
        self.ensure_latest_response(state['call']['visit_id'], state['call']['request_id'])
        action = resolution["action"]
        if action == "defer":
            return {"human_resolution": resolution}
        status = "confirmed" if action == "confirm" else "cancelled"
        result = self.store.decide(state["call"]["visit_id"], status,
            f"Human {resolution['operator']}: {resolution['note']}", resolution.get("slot"), operation_id=state['call']['request_id'] + '-human-' +
            hashlib.sha256(json.dumps(resolution, sort_keys=True).encode()).hexdigest())
        return {"human_resolution": resolution, "decision": result,
                "transcript": state["transcript"] + [{"role": "human", "text": resolution["note"]}]}

    @staticmethod
    def config(request_id):
        return {"configurable": {"thread_id": request_id}, "tags": ["mock-data", "text-simulation"]}

    @serialized
    def run(self, call: CallInput):
        config = self.config(call.request_id)
        previous = self.graph.get_state(config)
        if previous.values:
            if previous.values["call"] != call.model_dump():
                raise ValueError("request_id already belongs to different input")
            if not previous.next or "human_handoff" in previous.next:
                return previous.values
            return self.graph.invoke(None, config)
        return self.graph.invoke({"call": call.model_dump()}, config)

    def ensure_latest_response(self, visit_id, request_id):
        rows = self.store.rows('SELECT request_id FROM call_responses WHERE visit_id=? ORDER BY created_at DESC, request_id DESC LIMIT 1', (visit_id,))
        if not rows or rows[0]['request_id'] != request_id:
            raise ValueError('A newer customer response exists. Resolve the latest request instead.')

    @serialized
    def resume(self, request_id, resolution):
        state = self.graph.get_state(self.config(request_id))
        if "human_handoff" not in state.next:
            raise ValueError("No pending human handoff for this request")
        self.ensure_latest_response(state.values['call']['visit_id'], request_id)
        if resolution.get("action") not in {"confirm", "cancel", "defer"} or not resolution.get("operator") or not resolution.get("note"):
            raise ValueError("Supply action, operator and a nonempty note")
        if resolution["action"] == "confirm":
            from .models import SLOTS
            if resolution.get("slot") not in SLOTS or resolution.get("details_verified") is not True:
                raise ValueError("Human confirmation requires a valid slot and details_verified=true")
            if state.values["details"]["urgent"] and resolution.get("hazard_cleared") is not True:
                raise ValueError("Urgent confirmation requires hazard_cleared=true")
        return self.graph.invoke(Command(resume=resolution), self.config(request_id))

    def close(self):
        self.conn.close()
