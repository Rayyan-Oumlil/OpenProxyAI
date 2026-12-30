import { StrictMode } from 'react'
import { renderToString } from 'react-dom/server'
import { StaticRouter } from 'react-router-dom'
import App from './App.tsx'
import { LanguageContext, baseOf, languageOf, translate } from './i18n/language'

export { translate }

export function render(url: string): string {
  const language = languageOf(url)
  return renderToString(
    <StrictMode>
      <LanguageContext value={language}>
        <StaticRouter location={url} basename={baseOf(language)}>
          <App />
        </StaticRouter>
      </LanguageContext>
    </StrictMode>,
  )
}
