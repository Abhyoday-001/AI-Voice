from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Slot = Literal["09:00-11:00", "11:00-13:00", "14:00-16:00", "16:00-18:00"]
SLOTS = ["09:00-11:00", "11:00-13:00", "14:00-16:00", "16:00-18:00"]

class Details(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: Literal["en", "hi", "mixed"] = "en"
    intent: Literal["confirm", "cancel", "reschedule", "opt_out", "unclear"] = "unclear"
    appliance_problem: str | None = None
    address_landmark: str | None = None
    preferred_slot: Slot | None = None
    urgent: bool = False
    ambiguous: bool = False
    question: str | None = None

class CallInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    visit_id: str
    key: str | None = None
    reply: str = Field(default="", max_length=4000)
    request_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    inject_failure: bool = False
