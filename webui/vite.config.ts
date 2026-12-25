import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

const here = (path: string) => fileURLToPath(new URL(path, import.meta.url));

// One script and one stylesheet, which decreta graph puts inside the single page it writes,
// so the page works offline from a file. The source in decreta/design/app is the same one
// Decreta Cloud builds its map from.
export default defineConfig({
  plugins: [react()],
  // The source lives outside this folder, so React is found here, in one copy.
  resolve: { alias: { react: here("node_modules/react"), "react-dom": here("node_modules/react-dom") } },
  root: "../decreta/design/app",
  build: {
    outDir: "../map-build",
    emptyOutDir: true,
    cssCodeSplit: false,
    modulePreload: { polyfill: false },
    rollupOptions: {
      input: "../decreta/design/app/viewer.tsx",
      output: { entryFileNames: "decreta-map.js", assetFileNames: "decreta-map.css", codeSplitting: false },
    },
  },
});
