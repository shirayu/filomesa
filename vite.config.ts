import path from "node:path";
import react from "@vitejs/plugin-react";
import compression from "compression";
import { visualizer } from "rollup-plugin-visualizer";
import { defineConfig, type Plugin } from "vite";
import checker from "vite-plugin-checker";

const chunkMatchers = [
  {
    name: "vendor",
    match: (id: string) => id.includes("node_modules/react-dom/") || id.includes("node_modules/react/"),
  },
  {
    name: "router",
    match: (id: string) => id.includes("react-router"),
  },
  {
    name: "ui-radix",
    match: (id: string) => id.includes("@radix-ui/"),
  },
  {
    name: "query",
    match: (id: string) => id.includes("@tanstack/react-query"),
  },
  {
    name: "workflow-rules",
    match: (id: string) => id.includes("react-querybuilder") || id.includes("json-logic-js"),
  },
  {
    name: "emoji",
    match: (id: string) => id.includes("emoji-picker-react") || id.includes("flairup"),
  },
  {
    name: "i18n",
    match: (id: string) =>
      id.includes("i18next") || id.includes("react-i18next") || id.includes("i18next-browser-languagedetector"),
  },
  {
    name: "icons",
    match: (id: string) => id.includes("lucide-react"),
  },
  {
    name: "utils",
    match: (id: string) =>
      id.includes("clsx") || id.includes("class-variance-authority") || id.includes("tailwind-merge"),
  },
  {
    name: "markdown-html",
    match: (id: string) =>
      id.includes("/parse5@") ||
      id.includes("hast-util-raw") ||
      id.includes("hast-util-from-parse5") ||
      id.includes("hast-util-to-parse5"),
  },
  {
    name: "streamdown",
    match: (id: string) => id.includes("/streamdown@"),
  },
  {
    name: "markdown",
    match: (id: string) =>
      id.includes("remend") ||
      id.includes("react-markdown") ||
      id.includes("remark-gfm") ||
      id.includes("remark-parse") ||
      id.includes("remark-rehype") ||
      id.includes("rehype-raw") ||
      id.includes("micromark") ||
      id.includes("mdast-util-") ||
      id.includes("hast-util-") ||
      id.includes("unist-util-") ||
      id.includes("vfile"),
  },
] as const;

const getFakeSetupResponse = (route: string): Record<string, string> | undefined => {
  switch (route) {
    case "GET /setup/status":
      return { installation_status: "PENDING" };
    case "POST /setup/complete":
      return { admin_username: "fake-admin" };
    case "GET /ready":
      return { status: "ready" };
    default:
      return undefined;
  }
};

const isAutomationModule = (id: string) =>
  id.includes("/frontend/src/features/chat/automation/") ||
  id.includes("/frontend/src/pages/chat/hooks/useChatSessionLifecycle");

const isFakeSetupUnavailable = () => process.env.VITE_FAKE_SETUP_SCREEN_MODE === "unavailable";

const devCompressionPlugin = (): Plugin => ({
  name: "dev-compression",
  apply: "serve",
  configureServer(server) {
    server.middlewares.use(compression());
  },
});

const licenseModulesPlugin = (): Plugin => ({
  name: "license-modules",
  apply: "build",
  generateBundle(_options, bundle) {
    const moduleIds = new Set<string>();
    for (const output of Object.values(bundle)) {
      if (output.type === "chunk") {
        for (const moduleId of Object.keys(output.modules)) {
          moduleIds.add(moduleId.replaceAll("\\", "/"));
        }
      }
    }
    this.emitFile({
      type: "asset",
      fileName: "license-modules.json",
      source: JSON.stringify([...moduleIds].sort()),
    });
  },
});

const fakeSetupScreenPlugin = (): Plugin => ({
  name: "fake-setup-screen-api",
  apply: "serve",
  configureServer(server) {
    server.middlewares.use((request, response, next) => {
      const pathname = request.url?.split("?", 1)[0];
      const route = `${request.method ?? "GET"} ${pathname ?? ""}`;
      if (isFakeSetupUnavailable() && route === "GET /setup/status") {
        response.statusCode = 503;
        response.setHeader("Content-Type", "application/json");
        response.end(JSON.stringify({ detail: "Fake setup service unavailable" }));
        return;
      }
      const body = getFakeSetupResponse(route);

      if (body === undefined) {
        next();
        return;
      }

      response.statusCode = 200;
      response.setHeader("Content-Type", "application/json");
      response.end(JSON.stringify(body));
    });
  },
});

// https://vitejs.dev/config/
export default defineConfig(() => {
  const isSetupBuild = process.env.VITE_SETUP_BUILD === "true";
  const isFakeSetupScreen = process.env.VITE_FAKE_SETUP_SCREEN === "true";
  const buildChecksEnabled = process.env.VITE_BUILD_CHECKS !== "false";
  const bundleAnalysisEnabled = process.env.VITE_BUNDLE_ANALYZE === "true";

  return {
    plugins: [
      react(),
      ...(process.env.VITE_LICENSE_MANIFEST === "true" ? [licenseModulesPlugin()] : []),
      devCompressionPlugin(),
      ...(isFakeSetupScreen ? [fakeSetupScreenPlugin()] : []),
      ...(buildChecksEnabled
        ? [
            checker({
              // Vite root is ./frontend, but tsconfig.json lives at the repository root.
              typescript: { root: import.meta.dirname, tsconfigPath: "tsconfig.json" },
              biome: {
                command: "check",
              },
            }),
          ]
        : []),
      ...(bundleAnalysisEnabled
        ? [
            visualizer({
              filename: "./dist/stats.html",
              gzipSize: true,
              brotliSize: true,
            }),
          ]
        : []),
    ],
    root: "./frontend",
    build: {
      outDir: isSetupBuild ? "../dist/setup" : "../dist",
      // Suppress warnings for Shiki language files (lazy-loaded, max 780 KB)
      // Application bundles in assets/ are verified to stay under 500 KB via scripts/lint/py/repo/check_bundle_size.py
      chunkSizeWarningLimit: 1000,
      rollupOptions: {
        input: isSetupBuild ? { index: path.resolve(import.meta.dirname, "./frontend/setup.html") } : undefined,
        output: {
          manualChunks: (id) => {
            if (isAutomationModule(id)) {
              return "automation";
            }
            if (id.endsWith("/features/chat/sessions/InlineTitleEditor.tsx")) {
              return "chat-title-editor";
            }
            if (!id.includes("node_modules")) {
              return undefined;
            }
            for (const matcher of chunkMatchers) {
              if (matcher.match(id)) {
                return matcher.name;
              }
            }
            return undefined;
          },
          chunkFileNames: (chunkInfo) => {
            // Separate Shiki files (language grammars, themes, WASM) from application code
            const modulePaths = chunkInfo.moduleIds || [];
            const isShiki = modulePaths.some((id) => id.includes("shiki"));
            return isShiki ? "shiki/[name]-[hash].js" : "assets/[name]-[hash].js";
          },
        },
      },
    },
    base: isSetupBuild ? "./" : "/",
    resolve: {
      alias: {
        "@": path.resolve(import.meta.dirname, "./frontend/src"),
      },
    },
    server: {
      strictPort: true,
      allowedHosts: process.env.FILOMESA_DEV_FRONTEND_ADDITIONAL_ALLOWED_HOSTS
        ? process.env.FILOMESA_DEV_FRONTEND_ADDITIONAL_ALLOWED_HOSTS.split(",").map((host) => host.trim())
        : undefined,
      proxy: {
        "/api": {
          target: process.env.VITE_FILOMESA_API_URL!,
          changeOrigin: true,
          secure: false,
        },
        "/auth": {
          target: process.env.VITE_FILOMESA_API_URL!,
          changeOrigin: true,
          secure: false,
        },
        "/health": {
          target: process.env.VITE_FILOMESA_API_URL!,
          changeOrigin: true,
          secure: false,
        },
        "/ready": {
          target: process.env.VITE_FILOMESA_API_URL!,
          changeOrigin: true,
          secure: false,
        },
      },
    },
  };
});
