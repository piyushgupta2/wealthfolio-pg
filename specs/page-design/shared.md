# Shared design and behavior

Wealthfolio is an owner-only personal portfolio tracker. Use the personalized desktop Overview as the visual reference. Use charcoal surfaces, readable type, tabular numbers, soft dividers and semantic color backed by text. Show INR with Indian grouping and dates with explicit timezone or effective date as relevant.

Use the workspace reporting currency for calculations and document where display conversion is available. The INR/USD switch is a display preference. Keep assets in their native currency where useful. Apply a consistent FX snapshot when presenting one converted view.

**Estimated net worth** uses available latest observations against the applicable holdings and labels partial or pending inputs. **Last complete valuation** is a versioned published result. **Movement since last complete valuation** is the change between those displayed values. **Investment gain** excludes external flows and requires a supported calculation and range. Missing or unavailable data remains distinct from zero. Display XIRR with its scope and time window.

Reuse existing routes, shared components, private API access and publication jobs. Never merge results across published versions. Keep financial payloads and secrets out of logs. Separate source observation time from job run time. Keep previous published values available through pending and failed rebuilds.

Every page needs loading, empty, unavailable and failure behavior where applicable. Check 390 px and 1440 px layouts, keyboard focus, clear control labels, meaningful chart text equivalents, privacy masking in visible and accessible output, and semantic color contrast. Use the isolated demo and emulator for validation. Mock figures and charts are illustrative.
