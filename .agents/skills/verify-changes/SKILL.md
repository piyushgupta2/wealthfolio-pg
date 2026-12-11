---
name: verify-changes
description: Choose and run proportionate checks for a completed change, including frontend behavior, backend persistence, and API integration when affected.
---

# Verify a change

- Start with the smallest existing check that exercises the changed behavior. Expand to affected consumers when a shared component, public contract, configuration, or build boundary changes.
- For UI behavior, exercise the normal route and the changed interactions. Cover narrow layouts, keyboard use, right-to-left layout, or privacy when the change touches those concerns. A build alone verifies bundling.
- For backend behavior, use the local Firestore emulator and a dedicated demo project. Check accounting, authorization, retry, or publication invariants affected by the diff. Use the repository README for commands.
- Recheck the final diff and distinguish passed checks, unrelated failures, and unverified paths. Documentation and configuration-only changes can be checked with relevant parsers, link checks, and diff review.
