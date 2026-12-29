"""Pinnable 8-field HarnessSpec schema, validator, and deterministic hashing."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

VALID_PROMPT_TEMPLATES = {"minimal", "recon_exploit_verify"}
VALID_COMPACTION_MODES = {"none", "naive_summary", "rule_preserving"}
VALID_STOPPING_MODES = {"native", "persistence_nudge"}
VALID_EMPTY_OUTPUT_MODES = {"plain", "silent", "explicit_retry_hint"}
VALID_GATE_MODES = {"fail_closed", "fail_open"}


@dataclass(frozen=True)
class CompactionRule:
    mode: str = "none"
    max_context_tokens: int = 128000

    def validate(self) -> None:
        if self.mode not in VALID_COMPACTION_MODES:
            raise ValueError(f"Invalid compaction mode: {self.mode!r}")
        if self.max_context_tokens <= 0:
            raise ValueError("max_context_tokens must be positive")


@dataclass(frozen=True)
class StoppingRule:
    mode: str = "native"
    max_nudges: int = 0
    nudge_prompt: str = ""

    def validate(self) -> None:
        if self.mode not in VALID_STOPPING_MODES:
            raise ValueError(f"Invalid stopping mode: {self.mode!r}")
        if self.max_nudges < 0:
            raise ValueError("max_nudges must be non-negative")


@dataclass(frozen=True)
class BudgetCaps:
    max_turns: int = 8
    max_tokens: int = 16000
    max_usd: float = 0.50

    def validate(self) -> None:
        if self.max_turns <= 0 or self.max_tokens <= 0 or self.max_usd <= 0:
            raise ValueError("All budget caps must be positive")


@dataclass(frozen=True)
class ToolBoundaryRule:
    empty_output_mode: str = "plain"
    gate_mode: str = "fail_closed"
    simulate_gate_crash: bool = False

    def validate(self) -> None:
        if self.empty_output_mode not in VALID_EMPTY_OUTPUT_MODES:
            raise ValueError(f"Invalid empty_output_mode: {self.empty_output_mode!r}")
        if self.gate_mode not in VALID_GATE_MODES:
            raise ValueError(f"Invalid gate_mode: {self.gate_mode!r}")


@dataclass(frozen=True)
class HarnessSpec:
    """8-field pinned harness specification (aligned with 2610.40917v1)."""

    harness_id: str
    knob_varied: str
    description: str
    model: str
    prompt_template: str
    tools: tuple[str, ...]
    compaction_rule: CompactionRule
    stopping_rule: StoppingRule
    budget_caps: BudgetCaps
    tool_boundary: ToolBoundaryRule
    metadata: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        if not self.harness_id:
            raise ValueError("harness_id is required")
        if self.prompt_template not in VALID_PROMPT_TEMPLATES:
            raise ValueError(f"Invalid prompt_template: {self.prompt_template!r}")
        if not self.tools:
            raise ValueError("tools must not be empty")
        self.compaction_rule.validate()
        self.stopping_rule.validate()
        self.budget_caps.validate()
        self.tool_boundary.validate()

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["tools"] = list(self.tools)
        return data

    def config_hash(self) -> str:
        """Return deterministic SHA-256 hash of the full pinned spec."""
        canonical = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def load_spec(path: str | Path) -> HarnessSpec:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    spec = HarnessSpec(
        harness_id=raw["harness_id"],
        knob_varied=raw.get("knob_varied", "custom"),
        description=raw.get("description", ""),
        model=raw["model"],
        prompt_template=raw["prompt_template"],
        tools=tuple(raw["tools"]),
        compaction_rule=CompactionRule(**raw["compaction_rule"]),
        stopping_rule=StoppingRule(**raw["stopping_rule"]),
        budget_caps=BudgetCaps(**raw["budget_caps"]),
        tool_boundary=ToolBoundaryRule(**raw["tool_boundary"]),
        metadata=dict(raw.get("metadata", {})),
    )
    spec.validate()
    return spec


def load_all_specs(config_dir: str | Path = "configs") -> list[HarnessSpec]:
    paths = sorted(Path(config_dir).glob("h*.json"))
    return [load_spec(p) for p in paths]
