# Katalog frontend

React 18 + Vite + TypeScript (strict) + Tailwind CSS 4.

## Scripts

Run from this folder.

| Command | Purpose |
| --- | --- |
| `npm ci` | Install exact dependencies |
| `npm run dev` | Dev server on http://localhost:5173 (proxies `/api` and `/static` to http://localhost:8000) |
| `npm run build` | Typecheck (`tsc -b`) and production build |
| `npm run lint` | ESLint |
| `npm test` | Unit tests (`vitest run`) |

Design tokens and motion live in `src/index.css`, taken from `documentation/AESTHETIC.md`.