# Wave 8 implementation plan

Add a read-only assistant with two portfolio questions. The default reads the last complete publication and explains one set of aggregates locally. Optional Gemini text generation uses the model and key supplied to the backend. The UI previews the aggregate inputs, and an explicit approval binds the request to the selected question, pinned version, preview values and model. The provider receives the selected question and those aggregate facts.

Offer a separate, opt-in stdio MCP process that requires an explicit read scope per surface. Verify that a portfolio-only client cannot call the health tool or write portfolio data. The default process requires the Firestore emulator and a demo project. A live launcher requires explicit opt-in and its own read-only Firestore identity.

## Architecture impact

The assistant adds a provider call only after owner authorization and per-request approval. It uses a fixed Google endpoint, short timeouts and a bounded response. It has no provider tools or mutation permissions. The MCP process inherits local launcher permissions, opens no HTTP listener and has no write tool. Its optional dependency stays out of the default web and background jobs install. Neither surface adds persisted chat history or permission records.
