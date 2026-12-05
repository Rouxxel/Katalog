/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Backend address, for example https://api.example.com. Empty means same origin. */
  readonly VITE_API_BASE_URL?: string;
  /** Set to "true" to serve sample data without a backend. */
  readonly VITE_USE_MOCK_API?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
