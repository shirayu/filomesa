import path from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  ssr: {
    external: ["typescript"],
  },
  test: {
    // Frontend source only; scripts/**/*.test.ts is owned by vitest.scripts.config.ts.
    globals: true,
    clearMocks: true,
    restoreMocks: true,
    pool: "threads",
    fileParallelism: true,
    // Parallel test files must not share module-level singleton or mock state.
    // This matches the Vitest default; it is pinned here as an execution contract.
    isolate: true,
    projects: [
      {
        extends: true,
        test: {
          name: "dom",
          environment: "jsdom",
          include: ["frontend/src/**/*.test.{ts,tsx}", "examples/workflow/**/_tests/**/*.test.ts"],
          exclude: ["frontend/src/**/*.node.test.{ts,tsx}"],
          setupFiles: ["./frontend/src/test/setup.ts"],
        },
      },
      {
        extends: true,
        test: {
          name: "node",
          environment: "node",
          include: ["frontend/src/**/*.node.test.{ts,tsx}"],
          setupFiles: [],
        },
      },
    ],
    coverage: {
      provider: "v8",
      reporter: ["text", "cobertura"],
      reportsDirectory: "./coverage/frontend",
      include: ["frontend/src/**/*"],
      exclude: [
        "frontend/src/**/*.d.ts",
        "frontend/src/**/*.test.*",
        "frontend/src/**/*.config.*",
        "frontend/src/test/**/*",
        "frontend/src/types/api/**/*",
        "frontend/src/types/setup-api/**/*",
      ],
    },
  },
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "./frontend/src"),
      cookie: path.resolve(import.meta.dirname, "./frontend/src/test/shims/cookieShim.ts"),
      "use-sync-external-store/shim": path.resolve(
        import.meta.dirname,
        "./frontend/src/test/shims/useSyncExternalStoreShim.ts",
      ),
    },
  },
});
