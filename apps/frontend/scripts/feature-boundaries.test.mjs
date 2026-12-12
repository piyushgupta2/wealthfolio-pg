import assert from "node:assert/strict";
import test from "node:test";
import { ESLint } from "eslint";
import { fileURLToPath } from "node:url";

const cwd = fileURLToPath(new URL("../", import.meta.url));
const eslint = new ESLint({ cwd, overrideConfigFile: "eslint.boundaries.config.mjs" });
test("feature boundary rejects private imports and accepts owning and public imports", async () => {
  const [result] = await eslint.lintText(
    `import "@/features/ledger/activity-editor";
     import "../portfolio/dashboard-chart";
     import "@/features/ledger/accounts";
     import "./portfolio-positions";`,
    { filePath: "src/features/holdings/example.tsx" },
  );
  assert.deepEqual(result.messages.map((message) => message.line), [1, 2]);
});
