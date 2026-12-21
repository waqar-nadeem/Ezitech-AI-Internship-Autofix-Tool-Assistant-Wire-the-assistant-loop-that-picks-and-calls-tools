"""AutoFix Workshop Assistant Loop (Task 3)."""

from assistant.clients import (
    AssistantClient,
    ModelTurn,
    OpenAICompatibleClient,
    PlannedToolCall,
    RuleBasedFallbackClient,
    get_client,
)
from assistant.loop import TOOL_REGISTRY, run_assistant
from assistant.prompts import SYSTEM_PROMPT, TOOL_SCHEMAS
from assistant.schemas import (
    AssistantResult,
    JobCardDraft,
    LabourDraftItem,
    PartDraftItem,
    SafetyDraft,
    ToolCallRecord,
    parse_and_validate_draft,
)

__all__ = [
    "AssistantClient",
    "AssistantResult",
    "JobCardDraft",
    "LabourDraftItem",
    "ModelTurn",
    "OpenAICompatibleClient",
    "PartDraftItem",
    "PlannedToolCall",
    "RuleBasedFallbackClient",
    "SYSTEM_PROMPT",
    "SafetyDraft",
    "TOOL_REGISTRY",
    "TOOL_SCHEMAS",
    "ToolCallRecord",
    "get_client",
    "parse_and_validate_draft",
    "run_assistant",
]
