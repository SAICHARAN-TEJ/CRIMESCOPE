/** The product name, everywhere on the website and in the app. PRODUCT_NAME sets it on exported reports. */
export const BRAND = 'Markedline'
export const SOURCE_URL = 'https://github.com/SAICHARAN-TEJ/CRIMESCOPE'
/** Where buyers write to. Set VITE_SALES_EMAIL when the website is built. */
export const SALES_EMAIL = (import.meta.env.VITE_SALES_EMAIL ?? '').trim()
/** A PayPal payment link for one person and one year; the buyer enters the number of people. Set VITE_PAYPAL_LINK when the website is built. */
export const PAYPAL_LINK = (import.meta.env.VITE_PAYPAL_LINK ?? '').trim()
export const contactLink = (subject: string) =>
  SALES_EMAIL ? `mailto:${SALES_EMAIL}?subject=${encodeURIComponent(subject)}` : `${SOURCE_URL}/issues/new?title=${encodeURIComponent(subject)}`
