# General settings

**Route** `/settings`

Set reporting and regional preferences with clear ownership and a single time-zone control.

## Screen and behavior

- Use General, Accounts, Appearance and Market data tabs. Show base currency and one time zone selector. Describe the distinction between workspace base currency and the dashboard INR/USD display switch.
- Group language and regional formatting together. Preview date, time and Indian currency formatting using a sample amount.
- Use one save behavior per control. Show current value, validation, saving and saved states. Clearly warn when a base currency or timezone change affects calculation and display.

## Acceptance checks

- Only one timezone input writes the workspace timezone. A validation error points at its field.
- Switching display currency on Overview does not silently change the reporting base. Saved formats survive reload.

## Data and implementation boundary

Reuse workspace settings and shared formatters. Verify persistence semantics of the separate display-currency preference before adding storage.

[Shared design and behavior](shared.md)
