"""Which OpenRouter model each agent uses, from the settings (KAABIL_LLM_<ROLE>).

The graph (integrations/graph) never reads settings; it is handed an `AgentModels`, which builds a
LangChain runnable per agent role. Tests hand it a fake instead.

    models = AgentModels(settings.llm)
    out = models.structured("profile", ProfileTurnOut).invoke(messages)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from langchain_core.runnables import Runnable
from pydantic import BaseModel

from kaabil.core.config import LLMSettings
from kaabil.integrations import llm


@dataclass(frozen=True)
class AgentModels:
    settings: LLMSettings

    def model_id(self, role: str) -> str:
        return self.settings.model_for(role)

    def _kw(self, role: str) -> dict[str, Any]:
        s = self.settings
        return {
            "api_key": s.api_key,
            "base_url": s.base_url,
            "reasoning": s.reasoning_for(role),
            "timeout_s": s.timeout_s,
        }

    def chat(self, role: str, **kw: Any) -> Runnable[Any, Any]:
        """Plain text replies (e.g. a spoken question)."""
        return llm.with_fallbacks(
            self.model_id(role), self.settings.fallbacks_for(role), **(self._kw(role) | kw)
        )

    def structured[Out: BaseModel](
        self, role: str, schema: type[Out], method: llm.StructuredMethod = "json_schema", **kw: Any
    ) -> Runnable[Any, Out]:
        """Replies validated against one of the agent contracts in integrations/agents/."""
        return llm.structured(
            schema,
            self.model_id(role),
            self.settings.fallbacks_for(role),
            method=method,
            **(self._kw(role) | kw),
        )
