/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL: string | undefined
  /** "off" builds only the app, as customers run it. */
  readonly VITE_SITE: string | undefined
  /** Public address of the website, for links that search engines read. */
  readonly VITE_SITE_URL: string | undefined
  readonly VITE_SALES_EMAIL: string | undefined
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
