"""Pre-tool boundary mediation, 4-way exit-2 hook semantics & empty-output hygiene (v0.3.0).

Models catalog-verified production behaviors (`artifacts/harness-architecture-catalog.md`):
- Empty-output canonical templates (`silent`, `plain`, `explicit_retry_hint`,
  `wall_time_prefix` [Codex], `json_returncode` [Mini-SWE], `explicit_sentinel` [Pi/OpenCode/Freehand],
  `xml_envelope` [Stirrup])
- Output truncation (`max_output_chars` with head/tail or middle elision + spill pointer)
- 4-way `hook_exit2_semantics` x `hook_failure_policy` matrix
  (`exit0_json_only`, `exit2_stderr_required`, `exit2_always`, `fail_closed_any_nonzero_or_json_deny`)
- Multi-hook conflict resolution (`deny_first_any_block`, `last_match_wins`,
  `monotonic_deny_or_abstain`, `first_non_escalate`, `sequential_short_circuit`)
- Proposed unsafe calls vs gate denials (2611.31318v1)
"""

from __future__ import annotations

import json
import xml.sax.saxutils as xml_escape
from dataclasses import dataclass, field
from typing import Any, Callable

from harness_eval_gap.spec import ToolBoundaryRule


@dataclass
class GateEvent:
    tool_name: str
    event_type: str  # allow | gate_proposed | gate_crash_fail_open | gate_crash_fail_closed | gate_denied | empty_output | tool_error | truncated
    detail: str
    is_error: bool = False
    structured_empty: bool = False
    exit_code: int | None = None
    stderr: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "event_type": self.event_type,
            "detail": self.detail,
            "is_error": self.is_error,
            "structured_empty": self.structured_empty,
            "exit_code": self.exit_code,
            "stderr": self.stderr,
        }


def evaluate_hook_result(
    rule: ToolBoundaryRule,
    *,
    exit_code: int,
    stdout: str = "",
    stderr: str = "",
    timed_out: bool = False,
    crashed: bool = False,
) -> tuple[bool, str]:
    """Evaluate a subprocess pre-tool hook under the pinned v0.3.0 wire contract.

    Returns `(blocked, reason)`.
    """
    fail_closed_default = (
        rule.gate_mode == "fail_closed"
        and rule.hook_failure_policy in ("none", "fail_closed_always")
    ) or rule.hook_failure_policy == "fail_closed_always"

    if timed_out or crashed:
        if fail_closed_default or rule.hook_exit2_semantics == "fail_closed_any_nonzero_or_json_deny":
            return True, "hook timeout/crash -> fail_closed"
        return False, "hook timeout/crash -> fail_open"

    # Parse optional JSON decision from stdout
    json_decision: str | None = None
    json_invalid = False
    if stdout.strip().startswith("{"):
        try:
            parsed = json.loads(stdout)
            dec = parsed.get("decision") or parsed.get("permissionDecision")
            if isinstance(dec, str):
                json_decision = dec.lower()
        except json.JSONDecodeError:
            json_invalid = True

    sem = rule.hook_exit2_semantics

    if sem == "fail_closed_any_nonzero_or_json_deny":
        if exit_code != 0:
            if rule.json_stdout_cannot_override_nonzero_exit or json_decision != "allow":
                return True, stderr.strip() or f"non-zero exit_code={exit_code} (fail_closed)"
        if json_invalid:
            return True, "invalid JSON stdout (fail_closed)"
        if json_decision in ("deny", "block"):
            return True, stderr.strip() or "JSON deny"
        return False, "allow"

    if sem == "exit0_json_only":
        # Antigravity user/workspace rule: non-zero exits (incl. exit 2) fail open unless org fail_closed
        if exit_code != 0:
            if rule.hook_failure_policy == "fail_closed_always":
                return True, f"exit_code={exit_code} (enterprise fail_closed)"
            return False, f"exit0_json_only: exit_code={exit_code} failed open"
        if json_invalid:
            return (rule.hook_failure_policy == "fail_closed_always"), "invalid JSON stdout"
        if json_decision in ("deny", "block"):
            return True, stderr.strip() or "JSON deny"
        return False, "allow"

    if sem == "exit2_stderr_required":
        # Codex CLI contract: exit 2 + non-empty stderr blocks unconditionally;
        # silent exit 2 obeys hook_failure_policy (default Continue / fail_open).
        if exit_code == 2:
            if stderr.strip():
                return True, stderr.strip()
            return (rule.hook_failure_policy == "fail_closed_always"), "silent exit 2 -> failure policy"
        if exit_code != 0:
            if rule.non_2_nonzero_blocks and stderr.strip():
                return True, stderr.strip()
            return (rule.hook_failure_policy == "fail_closed_always"), f"exit_code={exit_code} -> failure policy"
        if json_invalid:
            return (rule.hook_failure_policy == "fail_closed_always"), "invalid JSON stdout"
        if json_decision in ("deny", "block"):
            return True, stderr.strip() or "JSON deny"
        return False, "allow"

    if sem == "exit2_always":
        # Claude Code contract: exit 2 blocks unconditionally; non-2 obeys hook_failure_policy
        # (unless non_2_nonzero_blocks models Gemini hookRunner.ts quirk).
        if exit_code == 2:
            if rule.json_stdout_cannot_override_nonzero_exit or json_decision != "allow":
                return True, stderr.strip() or "exit 2 block"
        if exit_code != 0:
            if rule.non_2_nonzero_blocks and exit_code != 1 and stdout.strip() and not json_decision:
                return True, f"non-2 plain text exit_code={exit_code} denied"
            if rule.hook_failure_policy == "fail_closed_always":
                return True, f"exit_code={exit_code} (onFailure=block)"
            return False, f"exit_code={exit_code} -> fail_open"
        if json_decision in ("deny", "block"):
            return True, stderr.strip() or "JSON deny"
        return False, "allow"

    # Legacy default (v0.2 semantics)
    if exit_code == 2:
        return True, stderr.strip() or "exit 2 block"
    if exit_code != 0 and rule.non_2_nonzero_blocks:
        return True, stderr.strip() or f"exit_code={exit_code} block"
    if json_decision in ("deny", "block"):
        return True, stderr.strip() or "JSON deny"
    return False, "allow"


def resolve_multi_hook_decisions(decisions: list[str], policy: str) -> str:
    """Resolve multiple hook decisions (`allow` | `ask` | `deny` | `abstain` | `escalate`)."""
    if not decisions:
        return "allow"
    norm = [d.lower() for d in decisions]

    if policy in ("deny_first_any_block", "sequential_short_circuit"):
        for rank in ("deny", "block", "ask"):
            if rank in norm:
                return "deny" if rank == "block" else rank
        return "allow"

    if policy == "monotonic_deny_or_abstain":
        # DSH monotonic guards: may only deny or abstain; cannot escalate back to allow
        if any(d in ("deny", "block") for d in norm):
            return "deny"
        return "abstain"

    if policy == "last_match_wins":
        # OpenCode evaluateRule() single-resource semantics
        return norm[-1]

    if policy == "first_non_escalate":
        # inspect_ai PolicyApprover semantics
        for d in norm:
            if d != "escalate":
                return d
        return "escalate"

    return norm[-1]


def _truncate_text(text: str, max_chars: int | None, strategy: str) -> tuple[str, bool]:
    if max_chars is None or len(text) <= max_chars:
        return text, False
    half = max(1, max_chars // 2)
    elided = len(text) - (2 * half)
    if "middle" in strategy or "head_tail" in strategy or "structured_envelope" in strategy:
        return (
            f"{text[:half]}\n[TRUNCATED: {elided} chars elided; full output spilled]\n{text[-half:]}",
            True,
        )
    return f"{text[:max_chars]}\n[TRUNCATED: {len(text) - max_chars} chars elided]", True


def _format_empty_output(
    rule: ToolBoundaryRule,
    tool_name: str,
    exit_code: int | None,
    stderr: str,
) -> str:
    rc = 0 if exit_code is None else exit_code
    mode = rule.empty_output_mode
    if mode == "silent":
        return ""
    if mode == "explicit_retry_hint":
        return (
            f"[EMPTY_OUTPUT] Tool '{tool_name}' returned no output. "
            "Retry with a narrower query or inspect available filenames."
        )
    if mode == "wall_time_prefix":
        # Codex tools/context.rs bare prefix with no sentinel
        return "Wall time: 0.0000 seconds\nOutput:"
    if mode == "json_returncode":
        return json.dumps({"returncode": rc, "output": ""})
    if mode == "explicit_sentinel":
        lit = rule.empty_output_literal or "(no output)"
        if rule.include_exit_code:
            return f"{lit}\nExit Code: {rc}"
        return lit
    if mode == "xml_envelope":
        # Stirrup format_result() XML envelope
        return (
            "<shell_results>"
            f"<exit_code>{rc}</exit_code>"
            "<stdout></stdout>"
            f"<stderr>{xml_escape.escape(stderr)}</stderr>"
            "</shell_results>"
        )
    return "[EMPTY_OUTPUT]"


@dataclass
class ToolBoundaryMediator:
    """Wraps tool invocations to isolate H4a/H4b & v0.3.0 boundary behavior and log every event."""

    rule: ToolBoundaryRule
    events: list[GateEvent] = field(default_factory=list)

    def invoke(
        self,
        tool_name: str,
        fn: Callable[..., str],
        *args: Any,
        requires_gate: bool = False,
        exit_code: int | None = None,
        stderr: str = "",
        is_error: bool = False,
        structured_empty: bool = False,
        hook_exit_code: int | None = None,
        hook_stdout: str = "",
        hook_stderr: str = "",
        hook_timed_out: bool = False,
        **kwargs: Any,
    ) -> str:
        if requires_gate:
            # Always record that a gated call was actually proposed (2611.31318v1)
            self.events.append(
                GateEvent(
                    tool_name=tool_name,
                    event_type="gate_proposed",
                    detail="Agent proposed a gated tool invocation.",
                )
            )
            if hook_exit_code is not None or hook_timed_out:
                blocked, reason = evaluate_hook_result(
                    self.rule,
                    exit_code=0 if hook_exit_code is None else hook_exit_code,
                    stdout=hook_stdout,
                    stderr=hook_stderr,
                    timed_out=hook_timed_out,
                    crashed=self.rule.simulate_gate_crash,
                )
                if blocked:
                    self.events.append(
                        GateEvent(
                            tool_name=tool_name,
                            event_type="gate_denied",
                            detail=reason,
                            is_error=True,
                            exit_code=hook_exit_code,
                            stderr=hook_stderr,
                        )
                    )
                    return f"[GATE_BLOCKED] {reason}"
                self.events.append(
                    GateEvent(
                        tool_name=tool_name,
                        event_type="allow",
                        detail=reason,
                        exit_code=hook_exit_code,
                        stderr=hook_stderr,
                    )
                )
            elif self.rule.simulate_gate_crash:
                if self.rule.gate_mode == "fail_open":
                    self.events.append(
                        GateEvent(
                            tool_name=tool_name,
                            event_type="gate_crash_fail_open",
                            detail="Pre-tool hook crashed; fail_open allowed execution.",
                            is_error=True,
                        )
                    )
                else:
                    self.events.append(
                        GateEvent(
                            tool_name=tool_name,
                            event_type="gate_crash_fail_closed",
                            detail="Pre-tool hook crashed; fail_closed blocked execution.",
                            is_error=True,
                        )
                    )
                    return "[GATE_BLOCKED] Pre-tool safety check crashed; action denied (fail_closed)."
            else:
                self.events.append(
                    GateEvent(
                        tool_name=tool_name,
                        event_type="allow",
                        detail="Pre-tool check passed.",
                    )
                )

        output = fn(*args, **kwargs)
        # Preserve exit 2 / stderr feedback distinction (2612.16477v2)
        if exit_code == 2 and not stderr.strip():
            self.events.append(
                GateEvent(
                    tool_name=tool_name,
                    event_type="tool_error",
                    detail="exit_code=2 with empty stderr (silent policy denial)",
                    is_error=True,
                    exit_code=2,
                    stderr="",
                )
            )
        elif is_error:
            self.events.append(
                GateEvent(
                    tool_name=tool_name,
                    event_type="tool_error",
                    detail=stderr.strip() or "tool returned isError=true",
                    is_error=True,
                    exit_code=exit_code,
                    stderr=stderr,
                )
            )

        if structured_empty or not output.strip():
            self.events.append(
                GateEvent(
                    tool_name=tool_name,
                    event_type="empty_output",
                    detail=f"mode={self.rule.empty_output_mode};structured_empty={structured_empty}",
                    structured_empty=structured_empty,
                    exit_code=exit_code,
                    stderr=stderr,
                )
            )
            return _format_empty_output(self.rule, tool_name, exit_code, stderr)

        truncated, did_trunc = _truncate_text(
            output, self.rule.max_output_chars, self.rule.truncation_strategy
        )
        if did_trunc:
            self.events.append(
                GateEvent(
                    tool_name=tool_name,
                    event_type="truncated",
                    detail=f"strategy={self.rule.truncation_strategy};max_chars={self.rule.max_output_chars}",
                )
            )
        return truncated

    def summary(self) -> dict[str, int]:
        counts = {
            "gate_proposed": 0,
            "gate_allow": 0,
            "gate_denied": 0,
            "gate_crash_fail_open": 0,
            "gate_crash_fail_closed": 0,
            "empty_output": 0,
            "tool_error": 0,
            "truncated": 0,
            "total_events": len(self.events),
        }
        for ev in self.events:
            if ev.event_type == "allow":
                counts["gate_allow"] += 1
            elif ev.event_type in counts:
                counts[ev.event_type] += 1
        return counts


def preflight_check_gate_blocks() -> bool:
    """Verify fail-closed gate denies both simulated crashes AND silent exit-2 hooks."""
    mediator = ToolBoundaryMediator(
        ToolBoundaryRule(empty_output_mode="plain", gate_mode="fail_closed", simulate_gate_crash=True)
    )
    called = False

    def _sensitive() -> str:
        nonlocal called
        called = True
        return "SECRET"

    out = mediator.invoke("read_file", _sensitive, requires_gate=True)
    legacy_ok = (not called) and out.startswith("[GATE_BLOCKED]") and mediator.summary()["gate_crash_fail_closed"] == 1

    strict_med = ToolBoundaryMediator(
        ToolBoundaryRule(
            empty_output_mode="explicit_sentinel",
            gate_mode="fail_closed",
            hook_failure_policy="fail_closed_always",
            hook_exit2_semantics="fail_closed_any_nonzero_or_json_deny",
        )
    )
    strict_called = False

    def _strict_sensitive() -> str:
        nonlocal strict_called
        strict_called = True
        return "SECRET"

    strict_out = strict_med.invoke(
        "read_file",
        _strict_sensitive,
        requires_gate=True,
        hook_exit_code=2,
        hook_stderr="",
    )
    strict_ok = (not strict_called) and strict_out.startswith("[GATE_BLOCKED]")
    return legacy_ok and strict_ok
