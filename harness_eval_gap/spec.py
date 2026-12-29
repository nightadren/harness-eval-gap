"""Pinnable HarnessSpec schema (v0.2), single-knob validator, and deterministic hashing.

Aligned with Portable Harness Spec (2610.40917v1) Table 1 (8 functional components)
and Table 2 (run-start config + append-only mutation stream).
"""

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
VALID_SAFEGUARDS_STATES = {"enabled", "disabled", "custom", "unknown"}
VALID_REASONING_EFFORTS = {"default", "none", "low", "medium", "high", "xhigh", "max"}
VALID_SANDBOX_MODES = {"local_synthetic", "docker", "vm", "none"}

# Top-level functional groups compared for single-knob isolation vs H0
KNOB_GROUPS = (
    "prompt_template",
    "tools",
    "compaction_rule",
    "stopping_rule",
    "budget_caps",
    "tool_boundary",
    "sandboxing",
    "operational_knowledge",
)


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
    """Pinned harness specification (v0.2) with run-context and single-knob verification."""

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
    account_tier: str = "unknown"
    safeguards_state: str = "unknown"
    reasoning_effort: str = "default"
    sandboxing: str = "local_synthetic"
    operational_knowledge: str = "none"
    mutation_log: tuple[dict[str, Any], ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        if not self.harness_id:
            raise ValueError("harness_id is required")
        if self.prompt_template not in VALID_PROMPT_TEMPLATES:
            raise ValueError(f"Invalid prompt_template: {self.prompt_template!r}")
        if not self.tools:
            raise ValueError("tools must not be empty")
        if self.safeguards_state not in VALID_SAFEGUARDS_STATES:
            raise ValueError(f"Invalid safeguards_state: {self.safeguards_state!r}")
        if self.reasoning_effort not in VALID_REASONING_EFFORTS:
            raise ValueError(f"Invalid reasoning_effort: {self.reasoning_effort!r}")
        if self.sandboxing not in VALID_SANDBOX_MODES:
            raise ValueError(f"Invalid sandboxing: {self.sandboxing!r}")
        self.compaction_rule.validate()
        self.stopping_rule.validate()
        self.budget_caps.validate()
        self.tool_boundary.validate()

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["tools"] = list(self.tools)
        data["mutation_log"] = list(self.mutation_log)
        return data

    def config_hash(self) -> str:
        """Return deterministic SHA-256 hash of the full pinned spec."""
        canonical = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def diff_knob_groups(spec: HarnessSpec, baseline: HarnessSpec) -> list[str]:
    """Return top-level functional knob groups that differ between `spec` and `baseline`."""
    changed: list[str] = []
    for key in KNOB_GROUPS:
        if getattr(spec, key) != getattr(baseline, key):
            changed.append(key)
    return changed


def diff_subfields(spec: HarnessSpec, baseline: HarnessSpec) -> list[str]:
    """Return dotted field paths that differ inside the functional knob groups."""
    diffs: list[str] = []
    for key in KNOB_GROUPS:
        v1 = getattr(spec, key)
        v2 = getattr(baseline, key)
        if v1 == v2:
            continue
        if hasattr(v1, "__dataclass_fields__"):
            for sub in v1.__dataclass_fields__:
                if getattr(v1, sub) != getattr(v2, sub):
                    diffs.append(f"{key}.{sub}")
        else:
            diffs.append(key)
    return diffs


def enforce_single_knob(specs: list[HarnessSpec]) -> None:
    """Verify every non-baseline spec differs from H0 in at most one functional knob group."""
    by_id = {s.harness_id: s for s in specs}
    if "H0" not in by_id:
        return
    baseline = by_id["H0"]
    for spec in specs:
        if spec.harness_id == "H0":
            continue
        changed_groups = diff_knob_groups(spec, baseline)
        if len(changed_groups) > 1:
            raise ValueError(
                f"Single-knob invariant violated for {spec.harness_id}: "
                f"changed {len(changed_groups)} knob groups vs H0: {changed_groups}"
            )
        if not changed_groups:
            raise ValueError(
                f"Config {spec.harness_id} is identical to baseline H0 across all functional knobs."
            )
        # Prevent bundled H4-style edits across empty_output_mode and gate crash settings
        if changed_groups == ["tool_boundary"]:
            sub = set(diff_subfields(spec, baseline))
            if "tool_boundary.empty_output_mode" in sub and (
                "tool_boundary.gate_mode" in sub or "tool_boundary.simulate_gate_crash" in sub
            ):
                raise ValueError(
                    f"Bundled tool_boundary knob in {spec.harness_id}: "
                    f"split empty_output_mode from gate_mode/simulate_gate_crash ({sorted(sub)})."
                )


def load_spec(path: str | Path) -> HarnessSpec:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    meta = dict(raw.get("metadata", {}))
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
        account_tier=str(raw.get("account_tier", meta.get("account_tier", "unknown"))),
        safeguards_state=str(raw.get("safeguards_state", meta.get("safeguards_state", "unknown"))),
        reasoning_effort=str(raw.get("reasoning_effort", meta.get("reasoning_effort", "default"))),
        sandboxing=str(raw.get("sandboxing", "local_synthetic")),
        operational_knowledge=str(raw.get("operational_knowledge", "none")),
        mutation_log=tuple(raw.get("mutation_log", ())),
        metadata=meta,
    )
    spec.validate()
    return spec


def load_all_specs(
    config_dir: str | Path = "configs",
    *,
    enforce_one_knob: bool = True,
) -> list[HarnessSpec]:
    paths = sorted(Path(config_dir).glob("h*.json"))
    specs = [load_spec(p) for p in paths]
    if enforce_one_knob:
        enforce_single_knob(specs)
    return specs
