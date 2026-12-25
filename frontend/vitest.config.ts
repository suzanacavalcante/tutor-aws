import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: {
    alias: {
      "@": fileURLToPath(new URL(".", import.meta.url)),
      "server-only": fileURLToPath(new URL("./tests/stub-server-only.ts", import.meta.url)),
    },
  },
  test: {
    environment: "node",
    include: ["tests/**/*.test.{ts,tsx}"],
    // os testes das rotas fazem muitas chamadas seguidas: o limite fica desligado, salvo nos testes dele
    env: { RATE_LIMIT_CHAT_PER_MINUTE: "0", RATE_LIMIT_PROGRESS_PER_MINUTE: "0", RATE_LIMIT_NOT_FOUND_PER_MINUTE: "0" },
  },
});
