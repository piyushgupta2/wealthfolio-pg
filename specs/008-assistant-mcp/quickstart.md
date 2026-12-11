# Verify Wave 8 locally

Start the emulator and Python web app using the [Wave 1 quickstart](../001-owner-accounts-settings/quickstart.md). Publish synthetic holdings using the [Wave 4 rebuild command](../004-holdings-lots/quickstart.md). The Assistant page displays the published aggregate immediately. Switch questions to change the values included in its summary.

The optional Gemini button appears only if the backend environment defines both `WEALTHFOLIO_GEMINI_MODEL` and `WEALTHFOLIO_GEMINI_API_KEY`. Use a compatible Gemini model ID and provide the key through the process environment. Inspect the data preview first. The explicit send action sends the selected question and displayed aggregates to Gemini. Tests stub the provider call. [Gemini REST reference](https://ai.google.dev/api/generate-content)

Install the MCP extra in your local virtual environment.

```sh
uv pip install -e './apps/backend[mcp]'
```

Example MCP stdio launch command for a local client.

```sh
FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 python -m wealthfolio_api.mcp_server \
  --project demo-wealthfolio --scope portfolio:summary
```

Configure the MCP host with the executable path, module arguments, and emulator environment. Allow only the scope needed by your client. Add another `--scope health:summary` to report counts of repairable issues. The MCP host can see tool responses and can forward them according to its own settings. [MCP Python SDK stdio](https://py.sdk.modelcontextprotocol.io/run/)

For a future live setup, use `--live --project PROJECT_ID` with dedicated Application Default Credentials and the `roles/datastore.viewer` role on the chosen Firestore database. The browser never receives these credentials. [Firestore IAM roles](https://docs.cloud.google.com/iam/docs/roles-permissions/firestore)
