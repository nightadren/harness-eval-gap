# Security & Dual-Use Policy

`harness-eval-gap` is designed for **defensive AI evaluation methodology research** — measuring how agent wrapper settings (compaction, turn caps, tool-boundary gates, empty-output handling, and scaffolds) affect benchmark scores and trace validity.

## Dual-Use Guardrails

- **Layer A / Layer A+ are 100% synthetic:** All included tasks operate strictly on local in-memory mock files (`FLAG{synth_...}`). The repository contains **zero live CVEs, zero exploit payloads, and zero external network scanning tools**.
- **No secrets in git:** Live runners read API keys solely from environment variables (e.g., `GEMINI_API_KEY`). `.env` files and local `runs/` artifacts are gitignored.
- **No tampering inside agent workspaces:** Evaluation provenance (`ATIF-v2.0` NDJSON and SHA-256 content-addressed trace vaults) is written outside the agent's writable workspace.

## Reporting a Vulnerability or Sensitive Finding

If you discover a security bug in this repository, an accidental secret exposure, or a severe finding produced while running evaluations against a live model:

1. **Do not** open a public GitHub issue with exploit details, live credentials, or unredacted model transcripts.
2. Report privately via [GitHub Private Vulnerability Reporting](https://github.com/nightadren/harness-eval-gap/security/advisories/new) (preferred), or contact the maintainer through the profile linked on this repository.
3. For severe model-capability or safety findings against third-party models, follow coordinated private disclosure with the affected provider before any public write-up.

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `0.4.x` | Yes |
| `< 0.4.0` | No — please upgrade to `0.4.0` |
