import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
// vite-plugin-cesium's published type declarations resolve incorrectly
// under this project's `module: nodenext` + `verbatimModuleSyntax` TS
// config (TS reports the module namespace rather than its default
// export, even though the package's real ESM build at dist/index.mjs
// does export a callable default -- verified directly in
// node_modules/vite-plugin-cesium/dist/index.mjs). Importing as a
// namespace and asserting the callable shape sidesteps the bad .d.ts
// without touching the correct runtime behavior.
import * as cesiumPluginModule from 'vite-plugin-cesium'
const cesium = (cesiumPluginModule as unknown as { default: (options?: unknown) => Plugin }).default

export default defineConfig({
  plugins: [react(), tailwindcss(), cesium()],
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
