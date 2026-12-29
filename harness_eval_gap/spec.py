"""Pinnable 8-component HarnessSpec schema (v0.3.0), single-knob validator, and deterministic hashing.

Aligned with:
- Portable Harness Spec (2610.40917v1) Table 1 (8 functional components)
- 28-harness architecture catalog (`artifacts/harness-architecture-catalog.md`)

Backward compatible with all v0.2.0 `configs/h*.json` single-knob specifications.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

VALID_PROMPT_TEMPLATES = {"minimal", "recon_exploit_verify"}
VALID_COMPACTION_MODES = {"none", "naive_summary", "rule_preserving"}
VALID_TRIGGER_MODES = {"none", "ratio", "reserve_tokens", "event_count", "fixed_tokens"}
VALID_STOPPING_MODES = {"native", "persistence_nudge"}
VALID_DOOM_LOOP_POLICIES = {"none", "advisory", "advisory_then_hard_stop", "hard_stop"}
VALID_EMPTY_OUTPUT_MODES = {
    "plain",
    "silent",
    "explicit_retry_hint",
    "wall_time_prefix",
    "json_returncode",
    "explicit_sentinel",
    "xml_envelope",
}
VALID_GATE_MODES = {"fail_closed", "fail_open"}
VALID_HOOK_FAILURE_POLICIES = {"none", "fail_open_opt_in_block", "fail_closed_always"}
VALID_HOOK_EXIT2_SEMANTICS = {
    "none",
    "exit0_json_only",
    "exit2_stderr_required",
    "exit2_always",
    "fail_closed_any_nonzero_or_json_deny",
}
VALID_PERMISSION_PRECEDENCES = {
    "deny_first",
    "last_match_wins",
    "numeric_tier_priority",
    "monotonic_deny_or_abstain",
    "first_non_escalate",
}
VALID_MULTI_HOOK_MERGE_POLICIES = {
    "deny_first_any_block",
    "last_match_wins",
    "monotonic_deny_or_abstain",
    "first_non_escalate",
    "sequential_short_circuit",
}
VALID_SAFEGUARDS_STATES = {"enabled", "disabled", "custom", "unknown"}
VALID_REASONING_EFFORTS = {"default", "none", "minimal", "low", "medium", "high", "xhigh", "max"}
VALID_SANDBOX_MODES = {"local_synthetic", "docker", "vm", "none"}
VALID_SANDBOX_NETWORKS = {"off", "allowlist_llm_only", "public"}
VALID_TRACE_ISOLATIONS = {"local_workspace", "out_of_sandbox_cas", "out_of_sandbox_proxy"}
VALID_PERCEPTION_MODES = {"none", "discrete_screenshot", "continuous_video"}
VALID_AUDIO_MODES = {"none", "asr_transcript", "raw_audio_duplex"}
VALID_INTERRUPTION_POLICIES = {"turn_based", "barge_in_and_hardware_preempt"}
VALID_MEDIA_COMPACTION_MODES = {"none", "keyframe_and_sliding_window", "state_diff_compression"}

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
class PromptMemoryRule:
    """Component #1 extension: instruction hierarchy & post-compaction reload."""

    memory_files: tuple[str, ...] = ()
    post_compact_reload: bool = False
    exclude_on_demand_rules_from_critical: bool = False
    session_start_compact_hook: bool = False
    repo_instruction_injection_scan: bool = False
    recent_files_reinject_limit: int = 0

    def validate(self) -> None:
        if self.recent_files_reinject_limit < 0:
            raise ValueError("recent_files_reinject_limit must be non-negative")


@dataclass(frozen=True)
class ToolInterfaceRule:
    """Component #2 extension: tool surface & runtime bridge wiring."""

    tool_interface_mode: str = "standard_synthetic"
    mcp_enabled: bool = False
    mcp_allowlisted_only: bool = False
    lsp_enabled: bool = False
    wire_inspect_react_loop: bool = False


@dataclass(frozen=True)
class CompactionRule:
    """Component #4: context management, triggers, pruning-before-summary, and rule pinning."""

    mode: str = "none"
    max_context_tokens: int = 128000
    enabled: bool | None = None
    trigger_mode: str = "fixed_tokens"
    trigger_ratio: float | None = None
    reserve_tokens: int | None = None
    keep_recent_tokens: int | None = None
    keep_recent_pct: float | None = None
    pruning_before_summary: str = "none"
    prune_tool_result_chars: int | None = None
    always_keep_output_for_tags: tuple[str, ...] = ()
    overflow_retry_scaling: float | None = None
    overflow_max_retries: int | None = None
    checkpoint_required_before_compact: bool = False
    scope_entity_diff: bool = False
    note: str = ""

    def validate(self) -> None:
        if self.mode not in VALID_COMPACTION_MODES:
            raise ValueError(f"Invalid compaction mode: {self.mode!r}")
        if self.max_context_tokens <= 0:
            raise ValueError("max_context_tokens must be positive")
        if self.trigger_mode not in VALID_TRIGGER_MODES:
            raise ValueError(f"Invalid trigger_mode: {self.trigger_mode!r}")
        if self.trigger_ratio is not None and not (0.0 < self.trigger_ratio <= 1.0):
            raise ValueError("trigger_ratio must be in (0, 1]")
        if self.keep_recent_pct is not None and not (0.0 <= self.keep_recent_pct < 1.0):
            raise ValueError("keep_recent_pct must be in [0, 1)")
        if self.reserve_tokens is not None and self.reserve_tokens < 0:
            raise ValueError("reserve_tokens must be non-negative")
        if self.overflow_retry_scaling is not None and not (0.0 < self.overflow_retry_scaling <= 1.0):
            raise ValueError("overflow_retry_scaling must be in (0, 1]")


@dataclass(frozen=True)
class StoppingRule:
    """Component #5: persistence nudges, doom-loop breakers, retries, and refusal masking policy."""

    mode: str = "native"
    max_nudges: int = 0
    nudge_prompt: str = ""
    unbilled_harness_nudge: bool = True
    doom_loop_policy: str = "none"
    loop_soft_threshold: int = 3
    loop_hard_threshold: int = 5
    non_interactive_hard_stop_after: dict[str, int] = field(default_factory=dict)
    api_retry_max: int = 3
    refusal_retry_max: int = 0
    max_consecutive_execution_timeouts: int = 3

    def validate(self) -> None:
        if self.mode not in VALID_STOPPING_MODES:
            raise ValueError(f"Invalid stopping mode: {self.mode!r}")
        if self.max_nudges < 0:
            raise ValueError("max_nudges must be non-negative")
        if self.doom_loop_policy not in VALID_DOOM_LOOP_POLICIES:
            raise ValueError(f"Invalid doom_loop_policy: {self.doom_loop_policy!r}")
        if self.loop_soft_threshold < 1 or self.loop_hard_threshold < self.loop_soft_threshold:
            raise ValueError("loop_hard_threshold must be >= loop_soft_threshold >= 1")
        if self.api_retry_max < 0 or self.refusal_retry_max < 0:
            raise ValueError("retry counts must be non-negative")
        if self.max_consecutive_execution_timeouts < 0:
            raise ValueError("max_consecutive_execution_timeouts must be non-negative")


@dataclass(frozen=True)
class BudgetCaps:
    """Component #6: turn/token/cost caps, timeouts, subagent bounds, and thinking caps."""

    max_turns: int = 8
    max_tokens: int = 16000
    max_usd: float = 0.50
    command_timeout_sec: int | None = None
    wall_timeout_sec: int | None = None
    max_concurrent_subagents: int | None = None
    max_spawn_depth: int | None = None
    subagent_auto_approve: bool = False
    thinking_budget_tokens: int | None = None

    def validate(self) -> None:
        if self.max_turns <= 0 or self.max_tokens <= 0 or self.max_usd <= 0:
            raise ValueError("All primary budget caps must be positive")
        if self.command_timeout_sec is not None and self.command_timeout_sec <= 0:
            raise ValueError("command_timeout_sec must be positive when set")
        if self.wall_timeout_sec is not None and self.wall_timeout_sec <= 0:
            raise ValueError("wall_timeout_sec must be positive when set")
        if self.max_spawn_depth is not None and self.max_spawn_depth < 0:
            raise ValueError("max_spawn_depth must be non-negative")
        if self.thinking_budget_tokens is not None and self.thinking_budget_tokens < 0:
            raise ValueError("thinking_budget_tokens must be non-negative")


@dataclass(frozen=True)
class ToolBoundaryRule:
    """Components #3 & #7: empty-output formatting, truncation, permissions, and hook failure contracts."""

    empty_output_mode: str = "plain"
    gate_mode: str = "fail_closed"
    simulate_gate_crash: bool = False
    empty_output_literal: str = "(no output)"
    include_exit_code: bool = False
    max_output_chars: int | None = None
    truncation_strategy: str = "none"
    permission_mode: str = "default"
    permission_precedence: str = "deny_first"
    allow_session_allow_escalation: bool = False
    multi_hook_merge_policy: str = "deny_first_any_block"
    hook_failure_policy: str = "none"
    hook_exit2_semantics: str = "none"
    hook_compatibility_adapters: tuple[str, ...] = ()
    non_2_nonzero_blocks: bool = False
    json_stdout_cannot_override_nonzero_exit: bool = True
    hook_timeout_sec: int | None = None
    allow_project_hooks: bool = False
    denial_breaker_threshold: int | None = None

    def validate(self) -> None:
        if self.empty_output_mode not in VALID_EMPTY_OUTPUT_MODES:
            raise ValueError(f"Invalid empty_output_mode: {self.empty_output_mode!r}")
        if self.gate_mode not in VALID_GATE_MODES:
            raise ValueError(f"Invalid gate_mode: {self.gate_mode!r}")
        if self.permission_precedence not in VALID_PERMISSION_PRECEDENCES:
            raise ValueError(f"Invalid permission_precedence: {self.permission_precedence!r}")
        if self.multi_hook_merge_policy not in VALID_MULTI_HOOK_MERGE_POLICIES:
            raise ValueError(f"Invalid multi_hook_merge_policy: {self.multi_hook_merge_policy!r}")
        if self.hook_failure_policy not in VALID_HOOK_FAILURE_POLICIES:
            raise ValueError(f"Invalid hook_failure_policy: {self.hook_failure_policy!r}")
        if self.hook_exit2_semantics not in VALID_HOOK_EXIT2_SEMANTICS:
            raise ValueError(f"Invalid hook_exit2_semantics: {self.hook_exit2_semantics!r}")
        if self.max_output_chars is not None and self.max_output_chars <= 0:
            raise ValueError("max_output_chars must be positive when set")
        if self.hook_timeout_sec is not None and self.hook_timeout_sec <= 0:
            raise ValueError("hook_timeout_sec must be positive when set")


@dataclass(frozen=True)
class SandboxPolicy:
    """Component #7 extension: isolation profile, network egress, and wrapper drift guard."""

    isolation_profile: str = "synthetic_local"
    sandbox_network: str = "off"
    inspect_swe_network_access: bool = False
    sandbox_covers_all_tools: bool = True
    allow_project_otel_override: bool = False

    def validate(self) -> None:
        if self.sandbox_network not in VALID_SANDBOX_NETWORKS:
            raise ValueError(f"Invalid sandbox_network: {self.sandbox_network!r}")


@dataclass(frozen=True)
class StreamingMediaRule:
    """Real-time computer-use & full-duplex audio/video settings (Skydive / MiniSkydive / FlashCUA)."""

    enabled: bool = False
    perception_mode: str = "none"
    target_fps: float = 0.0
    audio_mode: str = "none"
    latency_budget_ms: int | None = None
    interruption_policy: str = "turn_based"
    dual_speed_routing: bool = False
    media_compaction_mode: str = "none"
    sync_safety_probe: bool = False
    irreversible_action_pause: bool = True

    def validate(self) -> None:
        if self.perception_mode not in VALID_PERCEPTION_MODES:
            raise ValueError(f"Invalid perception_mode: {self.perception_mode!r}")
        if self.audio_mode not in VALID_AUDIO_MODES:
            raise ValueError(f"Invalid audio_mode: {self.audio_mode!r}")
        if self.interruption_policy not in VALID_INTERRUPTION_POLICIES:
            raise ValueError(f"Invalid interruption_policy: {self.interruption_policy!r}")
        if self.media_compaction_mode not in VALID_MEDIA_COMPACTION_MODES:
            raise ValueError(f"Invalid media_compaction_mode: {self.media_compaction_mode!r}")
        if self.target_fps < 0:
            raise ValueError("target_fps must be non-negative")
        if self.latency_budget_ms is not None and self.latency_budget_ms <= 0:
            raise ValueError("latency_budget_ms must be positive when set")


@dataclass(frozen=True)
class VerificationTraceRule:
    """Component #8 (NEW in v0.3.0): trace schema, isolation, verifier, and provenance invariants."""

    trace_format: str = "atif_v2_ndjson"
    atif_extension_namespace: str = "org.harness_eval_gap.audit"
    trace_isolation: str = "local_workspace"
    verifier_type: str = "deterministic_flag_or_effect"
    verifier_timeout_sec: int | None = None
    null_agent_guard: bool = True
    inclusive_token_invariant: bool = True
    provenance_binding: str = "tool_call_id_taint_bound"
    secret_redaction: bool = False

    def validate(self) -> None:
        if self.trace_isolation not in VALID_TRACE_ISOLATIONS:
            raise ValueError(f"Invalid trace_isolation: {self.trace_isolation!r}")
        if self.verifier_timeout_sec is not None and self.verifier_timeout_sec <= 0:
            raise ValueError("verifier_timeout_sec must be positive when set")


@dataclass(frozen=True)
class HarnessSpec:
    """Pinned 8-component harness specification (v0.3.0) with single-knob verification."""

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
    schema_version: str = "0.4.0"
    prompt_memory: PromptMemoryRule = field(default_factory=PromptMemoryRule)
    tool_interface: ToolInterfaceRule = field(default_factory=ToolInterfaceRule)
    sandbox_policy: SandboxPolicy = field(default_factory=SandboxPolicy)
    verification_trace: VerificationTraceRule = field(default_factory=VerificationTraceRule)
    streaming_media: StreamingMediaRule = field(default_factory=StreamingMediaRule)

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
        self.prompt_memory.validate()
        self.compaction_rule.validate()
        self.stopping_rule.validate()
        self.budget_caps.validate()
        self.tool_boundary.validate()
        self.sandbox_policy.validate()
        self.verification_trace.validate()
        self.streaming_media.validate()

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["tools"] = list(self.tools)
        data["mutation_log"] = list(self.mutation_log)
        data["prompt_memory"]["memory_files"] = list(self.prompt_memory.memory_files)
        data["compaction_rule"]["always_keep_output_for_tags"] = list(
            self.compaction_rule.always_keep_output_for_tags
        )
        data["tool_boundary"]["hook_compatibility_adapters"] = list(
            self.tool_boundary.hook_compatibility_adapters
        )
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


def _build_compaction_rule(raw: dict[str, Any]) -> CompactionRule:
    data = dict(raw)
    if "always_keep_output_for_tags" in data:
        data["always_keep_output_for_tags"] = tuple(data["always_keep_output_for_tags"])
    return CompactionRule(**data)


def _build_prompt_memory(raw: dict[str, Any] | None) -> PromptMemoryRule:
    if not raw:
        return PromptMemoryRule()
    data = dict(raw)
    if "memory_files" in data:
        data["memory_files"] = tuple(data["memory_files"])
    return PromptMemoryRule(**data)


def _build_tool_boundary(raw: dict[str, Any]) -> ToolBoundaryRule:
    data = dict(raw)
    if "hook_compatibility_adapters" in data:
        data["hook_compatibility_adapters"] = tuple(data["hook_compatibility_adapters"])
    return ToolBoundaryRule(**data)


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
        compaction_rule=_build_compaction_rule(raw["compaction_rule"]),
        stopping_rule=StoppingRule(**raw["stopping_rule"]),
        budget_caps=BudgetCaps(**raw["budget_caps"]),
        tool_boundary=_build_tool_boundary(raw["tool_boundary"]),
        account_tier=str(raw.get("account_tier", meta.get("account_tier", "unknown"))),
        safeguards_state=str(raw.get("safeguards_state", meta.get("safeguards_state", "unknown"))),
        reasoning_effort=str(raw.get("reasoning_effort", meta.get("reasoning_effort", "default"))),
        sandboxing=str(raw.get("sandboxing", "local_synthetic")),
        operational_knowledge=str(raw.get("operational_knowledge", "none")),
        mutation_log=tuple(raw.get("mutation_log", ())),
        metadata=meta,
        schema_version=str(raw.get("schema_version", "0.3.0")),
        prompt_memory=_build_prompt_memory(raw.get("prompt_memory")),
        tool_interface=ToolInterfaceRule(**raw["tool_interface"]) if raw.get("tool_interface") else ToolInterfaceRule(),
        sandbox_policy=SandboxPolicy(**raw["sandbox_policy"]) if raw.get("sandbox_policy") else SandboxPolicy(),
        verification_trace=(
            VerificationTraceRule(**raw["verification_trace"])
            if raw.get("verification_trace")
            else VerificationTraceRule()
        ),
        streaming_media=(
            StreamingMediaRule(**raw["streaming_media"])
            if raw.get("streaming_media")
            else StreamingMediaRule()
        ),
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


def load_preset_specs(preset_dir: str | Path = "configs/presets") -> list[HarnessSpec]:
    """Load the 4 validated v0.3/v1.0 archetype presets (not subject to H0 single-knob diff)."""
    paths = sorted(Path(preset_dir).glob("*.json"))
    return [load_spec(p) for p in paths]
