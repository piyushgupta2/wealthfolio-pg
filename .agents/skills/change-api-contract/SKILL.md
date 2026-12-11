---
name: change-api-contract
description: Add or change a FastAPI operation consumed by the React app when request fields, response shapes, status codes, pagination, or publication semantics may change.
---

# Change an API contract

- Read both app constitutions. Trace the FastAPI route, Pydantic models, data owner, TypeScript client, and screen or job that relies on the operation.
- Preserve existing callers when possible. If the contract must change, update production and consumption in the same change. Make required, optional, and nullable fields deliberate. Preserve exact decimal strings, date semantics, cursors, and version identifiers where applicable.
- Preserve the owner and same-origin checks, mutation bounds, and the established error shape. For queued actions, keep acceptance, status polling, and completion distinct.
- Verify the normal entry point and a representative rejected input or prior response shape. Use an isolated Firestore emulator project when persistence is involved. Exercise the browser consumer when its behavior changes.
