// TypeScript 7 no longer ships the classic JavaScript compiler API. Tools that
// load `typescript` at runtime for parsing or type-checking get the TypeScript 6
// API package as their own `typescript` dependency instead of the root TS 7 peer.
const TYPESCRIPT6_API = "npm:@typescript/typescript6@^6.0.2";
const TYPESCRIPT6_API_CONSUMERS = new Set([
  "@astrojs/check",
  "@typescript-eslint/project-service",
  "@typescript-eslint/tsconfig-utils",
  "@typescript-eslint/typescript-estree",
]);

function readPackage(pkg) {
  if (!TYPESCRIPT6_API_CONSUMERS.has(pkg.name)) {
    return pkg;
  }
  if (pkg.peerDependencies) {
    delete pkg.peerDependencies.typescript;
  }
  if (pkg.peerDependenciesMeta) {
    delete pkg.peerDependenciesMeta.typescript;
  }
  pkg.dependencies = { ...pkg.dependencies, typescript: TYPESCRIPT6_API };
  return pkg;
}

module.exports = { hooks: { readPackage } };
