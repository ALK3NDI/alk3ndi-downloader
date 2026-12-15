import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  base: "/alk3ndi-downloader/",
  build: { outDir: "dist", emptyOutDir: true },
});
