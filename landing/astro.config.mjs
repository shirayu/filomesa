import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "astro/config";
import expressiveCode from "astro-expressive-code";

export default defineConfig({
  site: "https://filomesa.shirayu.net",
  root: ".",
  srcDir: "./src",
  outDir: "./dist",
  publicDir: "./public",
  output: "static",
  integrations: [expressiveCode({ themes: ["github-dark"] })],
  vite: {
    plugins: [tailwindcss()],
    server: {
      allowedHosts: true,
    },
  },
});
