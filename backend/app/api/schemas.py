from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ExperimentCreate(BaseModel):
    name: str
    agent_configuration_id: str
    dataset_id: str
    dry_run: bool = False
    scenario_keys: list[str] | None = None


class AgentConfigurationCreate(BaseModel):
    name: str
    version: str = "1.0.0"
    provider: str
    model: str
    system_prompt: str
    temperature: float = 0.0
    max_tokens: int = 1200
    max_steps: int = 12
    timeout_seconds: int = 120
    tool_allowlist: list[str] = Field(default_factory=list)
    extra_params: dict[str, Any] = Field(default_factory=dict)


class SettingUpdate(BaseModel):
    value: dict[str, Any]


class DatasetImport(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    version: str
    description: str = ""
    scenarios: list[dict[str, Any]]
