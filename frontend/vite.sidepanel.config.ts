import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig, loadEnv } from "vite";

const frontend = fileURLToPath(new URL(".", import.meta.url));
const panel = resolve(frontend, "../sidepanel_template");

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, frontend, "VITE_");
  const mock = env.VITE_USE_MOCK_API === "true";
  const url = new URL(env.VITE_API_BASE_URL || "http://localhost:8000");
  const local = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
  if ((url.protocol !== "https:" && !(local && url.protocol === "http:"))
      || url.username || url.password || url.search || url.hash || url.pathname !== "/") {
    throw new Error("VITE_API_BASE_URL must be an HTTPS origin or a local development HTTP origin.");
  }

  return {
    root: panel,
    envDir: frontend,
    publicDir: false,
    base: "./",
    define: { "import.meta.env.VITE_API_BASE_URL": JSON.stringify(url.origin) },
    plugins: [
      {
        name: "panel-local-fonts",
        enforce: "pre",
        transform(source, id) {
          if (id.endsWith("/src/index.css")) {
            return source.replace(/^@import url\("https:\/\/fonts\.googleapis\.com\/[^"\n]+"\);\s*/m, "");
          }
        },
      },
      react(), tailwindcss(),
      {
        name: "package-chrome-panel",
        generateBundle() {
          const manifest = JSON.parse(readFileSync(resolve(panel, "manifest.json"), "utf8"));
          manifest.host_permissions = mock ? [] : [url.origin + "/*"];
          const connect = mock ? "'self' data: blob:" : "'self' " + url.origin;
          manifest.content_security_policy = {
            extension_pages: "script-src 'self'; object-src 'none'; connect-src " + connect +
              "; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; media-src 'self' blob: " +
              (mock ? "data:" : url.origin),
          };
          this.emitFile({ type: "asset", fileName: "manifest.json", source: JSON.stringify(manifest, null, 2) });
          for (const fileName of ["background.js", "assets/icon.png"]) {
            this.emitFile({ type: "asset", fileName, source: readFileSync(resolve(panel, fileName)) });
          }
        },
      },
    ],
    build: { rollupOptions: { input: resolve(panel, "popup.html") } },
  };
});
