# React + TypeScript + Vite

## Setup

Use Node.js 20.19+ or 22.12+ and npm. From this directory:

```bash
npm ci
cp .env.example .env
npm run dev
npm test
npm run lint
npm run build
```

Set `VITE_API_BASE_URL` to the reachable Backend origin. Set
`VITE_PUBLIC_BASE_URL` to the public frontend origin used in QR codes. Do not
leave it as `localhost` when testing from a phone. Camera/WebXR/AR testing
generally requires HTTPS.

## AR phone link

The Results page opens `/ar/:projectId` and encodes that page URL in the QR. Set
`VITE_PUBLIC_BASE_URL` to the public frontend origin; localhost is not reachable
from a phone. WebXR and camera access require HTTPS and both the frontend and
Backend asset URLs must be reachable with CORS configured for the frontend origin.

The dedicated AR page uses an exact pinned `@google/model-viewer@4.4.0` script.
It currently uses a placeholder asset lookup: `GET /projects/{projectId}` reading
`ar_asset_url`. Backend must confirm:

- Whether `GET /projects/{projectId}` is public or whether a dedicated public
  asset route is needed for the QR page.
- The exact GLB field name (`ar_asset_url` is the current placeholder).
- The optional iOS USDZ field name and whether it is `ios_src` or
  `usdz_asset_url`.
- Whether asset URLs are absolute or relative and whether they require signed URLs.
- The exact file-size field (`file_size_bytes` or `size_bytes`) and units.
- CORS origin allowlist and whether assets are served across the frontend origin.
- Whether missing or expired projects return HTTP 404 or 410 with the standard
  `{status,message,data,error,timestamp}` envelope.

An expiring signed asset URL is preferred for privacy and access control. The QR
contains only the project ID and no token or secret.

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the ESLint configuration

If you are developing a production application, we recommend updating the configuration to enable type-aware lint rules:

```js
export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...

      // Remove tseslint.configs.recommended and replace with this
      tseslint.configs.recommendedTypeChecked,
      // Alternatively, use this for stricter rules
      tseslint.configs.strictTypeChecked,
      // Optionally, add this for stylistic rules
      tseslint.configs.stylisticTypeChecked,

      // Other configs...
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])

```

You can also install [eslint-plugin-react-x](https://npmx.dev/package/eslint-plugin-react-x) and [eslint-plugin-react-dom](https://npmx.dev/package/eslint-plugin-react-dom) for React-specific lint rules:

```js
// eslint.config.js
import reactX from 'eslint-plugin-react-x'
import reactDom from 'eslint-plugin-react-dom'

export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...
      // Enable lint rules for React
      reactX.configs['recommended-typescript'],
      // Enable lint rules for React DOM
      reactDom.configs.recommended,
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])

```
