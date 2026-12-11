import { defineConfig } from "vitest/config";

export default defineConfig({
  ssr: {
    external: ["typescript"],
  },
  test: {
    environment: "node",
    include: ["scripts/**/*.test.ts"],
    globals: true,
    clearMocks: true,
  },
});
