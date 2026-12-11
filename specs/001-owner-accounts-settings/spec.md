# Feature Specification: Wave 1 Owner Access, Accounts, and Settings

**Feature Branch**: feat/python-backend

**Created**: 2026-12-05

**Status**: Draft

**Input**: Create the first usable wave of the single-owner web rewrite from the backend architecture and constitution. The owner confirmed managed sign-in, a core portfolio release through Wave 5, and staying within free allowances.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Open a private workspace (Priority: P1)

As the owner, I can sign in through the deployment's managed sign-in and open my
single workspace in a browser. I land on the accounts screen and can navigate to
settings.

**Why this priority**: The owner needs a private place to manage accounts and
preferences before adding financial records.

**Independent Test**: Open the app as the configured owner, then repeat with
no signed-in identity and with a different authenticated identity.

**Acceptance Scenarios**:

1. **Given** the configured owner, **when** they complete managed sign-in, **then**
   the app opens the one workspace and offers the accounts and settings screens.
2. **Given** an anonymous visitor or a different signed-in identity, **when**
   they request a private screen or try to read or change workspace data,
   **then** access is denied and private data is neither disclosed nor changed.
3. **Given** an authenticated owner on a fresh workspace, **when** the accounts
   screen loads with no accounts, **then** it shows an empty state with a way to
   add the first account.

### User Story 2 - Manage financial accounts (Priority: P2)

As the owner, I can set up and organize my accounts so later waves can associate
activities and holdings with the right account.

**Why this priority**: Account metadata is the foundation for the ledger, import,
and portfolio views.

**Independent Test**: Starting with an authorized empty workspace, create two
accounts in different currencies, edit one, archive it, then restore it. Reload
between operations and verify the account identity and state are preserved.

**Acceptance Scenarios**:

1. **Given** an empty accounts list, **when** the owner supplies valid account
   details and saves, **then** the account appears in the list and remains
   available after reload.
2. **Given** two accounts, **when** the owner edits one, **then** the app saves
   the changes against the existing account and leaves the other account intact.
3. **Given** an active account, **when** the owner archives it, **then** it is
   excluded from the active accounts list and remains available in the archived
   list. Restoring it returns it to the active list.
4. **Given** an account with no dependent financial records, **when** the owner
   explicitly confirms deletion, **then** the app removes that account.
   An account with dependent records is refused and can still be archived.

### User Story 3 - Configure workspace conventions (Priority: P3)

As the owner, I can select the workspace's base currency and timezone so future
reporting and date-based views use my preferences.

**Why this priority**: Later waves need consistent valuation and calendar settings
before financial data is introduced.

**Independent Test**: Save a base currency and timezone, reload, and verify the
choices are displayed and existing accounts retain their own currencies.

**Acceptance Scenarios**:

1. **Given** the workspace settings form, **when** the owner saves a supported
   base currency and timezone, **then** both values remain selected after reload.
2. **Given** accounts in different currencies, **when** the owner changes the
   base currency, **then** the change applies to the workspace preference and
   leaves all account currencies intact.
3. **Given** saved settings, **when** an invalid currency or timezone is
   submitted, **then** the app explains which value must change and preserves
   the last saved settings.

### Edge Cases

- If the owner's authorization expires, the work in progress remains unsaved and
  the app prompts the owner to authenticate again before allowing another save.
- If an account name is blank or a selected value is invalid, the app identifies
  the invalid field and preserves existing records.
- If a save fails, the app reports failure and shows the previously saved values
  as current. The owner can retry using the information they entered.
- If an owner opens a feature reserved for a later wave, the app shows that it is
  unavailable and offers a way back to the accounts screen.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001** The app MUST authorize exactly one configured owner through managed
  sign-in and give that owner access to one workspace.
- **FR-002** The app MUST deny data reads and mutations to anonymous, other, and
  expired identities. Any local development access MUST be unavailable in production.
- **FR-003** The owner MUST be able to list active and archived accounts and create
  or edit an account's name, type, currency, and tracking preference. Tracking
  preferences describe the future ledger or holdings mode.
- **FR-004** The app MUST retain a stable account identity across metadata edits,
  archiving, and restoration. Archive operations MUST preserve the account record.
- **FR-005** The app MUST require confirmation before deleting an account and
  deny deletion if financial records depend on it.
- **FR-006** The owner MUST be able to view, change, and persist the workspace base
  currency and timezone independently of individual account metadata.
- **FR-007** The app MUST validate account and workspace inputs before saving and
  report field errors without changing the prior saved state.
- **FR-008** The app MUST acknowledge a successful save only after the change is
  durable. It MUST communicate failed saves and let the owner retry.
- **FR-009** The web shell MUST offer only the accounts and settings workflows
  delivered in this wave and direct the owner back to accounts from unavailable
  feature URLs.
- **FR-010** Ordinary Wave 1 workflows MUST operate within the approved free
  usage allowances. If an operation cannot proceed within those allowances, the
  app MUST report it as unavailable or deferred without claiming it succeeded.

### Key Entities *(include if feature involves data)*

- **Owner identity** represents the one person allowed to view and change the workspace.
- **Workspace settings** contain the base currency and timezone for the single workspace.
- **Financial account** represents a brokerage, cash, or other supported financial
  account. It has a stable identity, name, type, currency, tracking preference,
  and active or archived state.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001** The configured owner can sign in, add their first account, and set
  the base currency and timezone in one browser session within three minutes
  after the managed sign-in completes.
- **SC-002** In a workspace with 10 accounts, create, edit, archive, and restore
  operations persist across reloads and change only the intended account.
- **SC-003** Anonymous access, a signed-in non-owner, and an expired owner session
  each produce zero successful workspace reads or mutations in the access checks.
- **SC-004** Invalid names, currencies, and timezones each produce a field-level
  message, with zero changes to the last saved account or settings.
- **SC-005** A Wave 1 smoke check covers owner access, accounts, and settings
  within the approved free usage allowances.

## Assumptions

- The approved first release is the core portfolio through Wave 5. Wave 1
  delivers owner access, account metadata, base currency, and timezone. Ledger
  entry and CSV import, provider jobs and prices, holdings, net worth, and
  performance arrive in later waves. The hosting platform remains open.
- Managed owner sign-in is a deployment dependency. Local development may use
  a local-only owner identity and non-production data.
- The free tier is a hard constraint. Future quota-heavy imports and rebuilds
  defer or resume when capacity becomes available.
- Archiving is the normal way to retire accounts. Confirmed deletion of empty
  accounts is the Wave 1 default. The owner selects supported workspace defaults.
- Design inputs are the [backend architecture](../../apps/backend/ARCHITECTURE.md)
  and [constitution v1.0.0](../../.specify/memory/constitution.md).
