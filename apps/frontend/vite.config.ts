import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { defineConfig } from "vite";

const root = import.meta.dirname;
const logoFolder = path.join(root, "public/ticker-logos");
const logos = readdirSync(logoFolder, { recursive: true, encoding: "utf8" }).filter((entry) =>
  /\.(png|webp|svg)$/i.test(entry),
);

export default defineConfig(({ command }) => ({
  root,
  publicDir: command === "serve" ? "public" : false,
  plugins: [
    react(),
    tailwindcss(),
    {
      name: "ticker-logos",
      apply: "build",
      generateBundle() {
        for (const logo of logos) {
          this.emitFile({
            type: "asset",
            fileName: `assets/ticker-logos/${logo}`,
            source: readFileSync(path.join(logoFolder, logo)),
          });
        }
      },
    },
  ],
  define: {
    __WEALTHFOLIO_TICKER_LOGOS__: JSON.stringify(logos.map((logo) => `/ticker-logos/${logo}`)),
  },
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
}));
