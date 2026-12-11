#!/usr/bin/env node

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const REPO_ROOT = path.resolve(__dirname, "../../..");

const MANIFEST_FILE = path.join(REPO_ROOT, "frontend/src/constants/route-manifest.json");
const OUTPUT_FILE = path.join(REPO_ROOT, "frontend/src/constants/routes.gen.ts");

function loadRouteManifest() {
  const manifest = JSON.parse(fs.readFileSync(MANIFEST_FILE, "utf8"));

  if (!Array.isArray(manifest) || manifest.length === 0) {
    throw new Error("Route manifest must be a non-empty array");
  }

  const names = new Set();
  const paths = new Set();
  for (const entry of manifest) {
    if (
      !entry ||
      typeof entry.name !== "string" ||
      !/^[A-Z][A-Z0-9_]*$/.test(entry.name) ||
      typeof entry.path !== "string" ||
      !entry.path.startsWith("/")
    ) {
      throw new Error(`Invalid route manifest entry: ${JSON.stringify(entry)}`);
    }
    if (names.has(entry.name)) {
      throw new Error(`Duplicate route name: ${entry.name}`);
    }
    if (paths.has(entry.path)) {
      throw new Error(`Duplicate route path: ${entry.path}`);
    }
    names.add(entry.name);
    paths.add(entry.path);
  }

  return [...manifest].sort((left, right) => left.name.localeCompare(right.name));
}

/**
 * Load the route manifest and generate route definitions
 */
function generateRoutes() {
  try {
    const routes = loadRouteManifest();
    const routeEntries = routes.map(({ name, path: routePath }) => `  ${name}: "${routePath}"`);

    // Generate TypeScript code
    const content = `// This file is auto-generated. Do not edit directly.
// Generate routes from frontend/src/constants/route-manifest.json: task build:setup:generate

export const ROUTES = {
${routeEntries.join(",\n")}
} as const;

export type Route = (typeof ROUTES)[keyof typeof ROUTES];
`;

    // Write to file
    fs.writeFileSync(OUTPUT_FILE, content, "utf8");

    console.log("✅ Routes generated successfully!");
    console.log(`📄 Generated ${routes.length} routes:`);

    routes.forEach(({ name, path: routePath }) => {
      console.log(`   ${name}: "${routePath}"`);
    });
  } catch (error) {
    console.error("❌ Error generating routes:", error.message);
    process.exit(1);
  }
}

// Execute script
generateRoutes();
