import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import path from "node:path";
import { defineConfig } from "vite";

const root = import.meta.dirname;
export default defineConfig({
  root,
  publicDir: false,
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: [
      { find: /^@\/adapters$/, replacement: path.join(root, "src/adapters/index") },
      { find: "@wealthfolio/ui", replacement: path.resolve(root, "../../packages/ui/src") },
      { find: "@", replacement: path.join(root, "src") },
    ],
  },
  server: {
    host: "127.0.0.1",
    strictPort: true,
    proxy: { "/api": "http://127.0.0.1:8001" },
  },
});
