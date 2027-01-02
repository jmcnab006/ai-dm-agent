"""Serializable action-choice continuation."""
from typing import Any, Dict, List
from pydantic import BaseModel

class PendingAction(BaseModel):
    id: str
    action: str
    inputs: Dict[str, Any]
    requirements: List[Dict[str, Any]]


from pydantic import Field

class ExecutionFrame(BaseModel):
    """A suspended catalog action or persistent operation sequence."""
    id: str
    action: str
    inputs: Dict[str, Any]
    window_id: str = ""
    checkpoints: Dict[str, Any] = Field(default_factory=dict)
