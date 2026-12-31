import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import civicLanguage from "./civic-language-plugin.js";

export default defineConfig({
  plugins: [react({ babel: { plugins: [civicLanguage] } })],
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          framework: ["react", "react-dom", "react-router-dom"],
          charts: ["recharts"],
          maps: ["react-leaflet", "leaflet"],
        },
      },
    },
  },
  server: {
    port: 5173,
    open: false,
  },
});
