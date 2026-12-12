# Import activities

**Route** `/import` and `?account=…`

Validate a broker CSV and confirm the right rows into the right account.

## Screen and behavior

- Use two clear stages, Upload and Review. Stage one includes target account, CSV picker and a downloadable example that passes validation in a seeded demo. Explain the web row/file limits and source ID purpose in context.
- Preview shows target account, filename, count of eligible and blocked rows, Issues only and All rows, and grouped errors with row numbers and a correction instruction. Changing file or account invalidates the preview.
- Enable confirmation only for the current valid preview. On success show committed and skipped counts and a link back to scoped Activities. Distinguish job publication status from import success.

## Acceptance checks

- A bundled example previews without errors in the demo. An invalid file shows why Confirm is disabled and how to fix it.
- Changing the target account after preview requires revalidation. Retrying a confirmed import does not duplicate rows.

## Data and implementation boundary

Preserve server preview digest validation and idempotent commit behavior. Keep unsupported activity types out of the sample and verify referenced instruments exist or use account-only entries.

[Shared design and behavior](shared.md)
