# Portfolio assistant

**Route** `/assistant`

Read an explanation grounded in the last complete private portfolio values.

## Screen and behavior

- Keep the question picker for published net worth and account values. Render the local answer first and show the effective date and facts used.
- When external explanation is configured, show which question and values will be sent and require the explicit Send to Gemini action. Show loading, response and recoverable error inline.
- Privacy mode masks figures and prevents accidental sharing through the assistant flow. Keep answer and facts on the same published version.

## Acceptance checks

- Selecting a question runs the local preview without sending data to Gemini. External sending occurs only after the explicit action.
- Switching topics or publication versions updates the facts and consent context together.

## Data and implementation boundary

Reuse the existing assistant preview and explanation endpoints and model availability guard.

[Shared design and behavior](shared.md)
