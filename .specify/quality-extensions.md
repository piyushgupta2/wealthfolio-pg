# Quality extensions

The registered hooks in `extensions.yml` run after the corresponding Spec Kit
lifecycle command, rather than appearing as optional prompts. Codex must invoke
and wait for each mandatory hook; `auto_execute_hooks` alone does not execute them.

| Stage | Required reviews |
| --- | --- |
| Plan | Security Review plan; Architecture Guard violation detection |
| Tasks | Security Review tasks; Architecture Guard refactor recommendations |
| Implement | QA; Security Review branch; Architecture Guard implementation review; SpecAssay gate; Verify |

QA must use loopback services, the Firestore emulator, and synthetic data. Reviews
are agent-guided; a missing tool or insufficient evidence must be reported as an
unverified limitation, not a pass. These hooks are triggered by the Spec Kit skills,
not by arbitrary code changes or Git commits. See each generated Codex skill for
its prerequisites and usage.

## SpecAssay pilot

The gate and `.github/workflows/specassay.yml` cover only
`specs/012-quality-traceability/`, using its `registry.md`. They do not yet cover
product specifications. The single pilot criterion is explicitly tracked as debt;
a passing gate does not mean it has been tested. Expand the configured spec and
task paths only as features adopt unique durable IDs and `**Carries**:` annotations.
Existing feature-local IDs repeat between specifications and cannot be treated as a
single registry without reconciliation. A test name alone does not prove a passing
execution; configure JUnit results if execution proof is required. Local trace
manifests are ignored by Git and CI publishes them as build artifacts.

## Local compatibility changes

Verify 1.0.3's script identifiers were renamed in its manifest for Spec Kit 1.5.0.
QA 1.0.0's generated Codex skill uses the workspace prerequisite script; its
upstream-generated path does not exist. Recheck these adjustments after upgrading
or regenerating either extension.
