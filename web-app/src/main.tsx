import { StrictMode } from 'react'
import { createRoot, hydrateRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import './index.css'
import './design.css'
import './checkpoint.css'
import App from './App.tsx'
import { LanguageContext, baseOf, languageOf } from './i18n/language'

const root = document.getElementById('root')!
const language = languageOf(window.location.pathname)
const app = (
  <StrictMode>
    <LanguageContext value={language}>
      <BrowserRouter basename={baseOf(language)}>
        <App />
      </BrowserRouter>
    </LanguageContext>
  </StrictMode>
)

// Pages are pre-rendered at build time; hydrate when markup exists, render otherwise (dev server).
// The one 404 page is in English, so an unknown French address is rendered again in French.
const prerendered = root.hasChildNodes() && document.documentElement.lang === language
document.documentElement.lang = language
if (prerendered) {
  hydrateRoot(root, app)
} else {
  createRoot(root).render(app)
}
