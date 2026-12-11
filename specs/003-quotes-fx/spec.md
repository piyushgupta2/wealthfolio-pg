# Wave 3 specification

The owner can select an instrument or currency pair, see its last stored value
and observation date, review up to 366 days per history request, and add or
remove a date-specific manual override. The browser reads stored values and
explicitly queues a refresh. It never contacts market sources.

The same worker handles scheduled and manual refreshes. An active execution
coalesces duplicate requests and an expired execution cannot publish. A failed
source leaves its last available observation readable. Historical closes and FX
are stored in monthly buckets. A corrected historical input or owner override
advances the accounting input revision. The background command can backfill
bounded ranges and import manual prices from a consistent legacy snapshot
without replacing different owner values.

Local acceptance exercises a synthetic scheduled refresh, an owner-queued
refresh, override precedence during a refresh, and retained history. Enable
live polling and provisioning only after the owner confirms provider coverage
and quota capacity. [Design and acceptance](plan.md) · [Local quickstart](quickstart.md)
