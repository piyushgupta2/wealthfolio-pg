# Quality extensions

These community extensions are installed for Codex and registered in `extensions.yml`:

| Extension | Use |
| --- | --- |
| QA | `$speckit-qa-run` validates a feature's acceptance scenarios. Use loopback services, the Firestore emulator, and synthetic data. |
| Security Review | `$speckit-security-review-plan`, `$speckit-security-review-tasks`, and `$speckit-security-review-branch` review the relevant security boundary. |
| Verify | `$speckit-verify-run` reports implementation gaps against feature artifacts. `$speckit-converge` can turn gaps into tasks. |
| Architecture Guard | `$speckit-architecture-guard-ag-review-implementation` and `$speckit-architecture-guard-ag-verify` review architecture and feature alignment. |
| SpecAssay Check | `$speckit-specassay-check-gate` checks a dedicated ID registry and traceability annotations. |

All lifecycle hooks are optional. SpecAssay's hook is disabled until a registry and
traceability conventions are established: the existing feature-local IDs are reused
across specs, while SpecAssay expects a single durable registry and task annotations.
Its config includes the repository's source and test paths. Do not treat an empty
registry or a test name alone as proof of passing tests. No SpecAssay CI gate is installed.

Local compatibility changes: Verify 1.0.3's script identifiers were renamed in its
manifest for Spec Kit 1.5.0. QA 1.0.0's generated Codex skill uses the workspace
prerequisite script; its upstream-generated path does not exist. Recheck these
adjustments after upgrading or regenerating either extension.
