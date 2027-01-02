import { defineConfig } from "vite";
export default defineConfig({
  publicDir: false,
  build: {
    outDir: "../management/static",
    emptyOutDir: true,
    modulePreload: false,
    sourcemap: false,
  },
});
