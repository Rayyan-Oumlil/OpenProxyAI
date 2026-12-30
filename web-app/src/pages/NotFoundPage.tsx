import { useEffect } from 'react';
import { Link } from 'react-router-dom';
import { DOCS_URL } from '../lib/links';
import { useT } from '../i18n/language';

const button = { fontSize: 16, padding: '0 24px', minHeight: 48 };

export default function NotFoundPage() {
  const t = useT();
  useEffect(() => { document.title = t('Page not found | OpenProxyAI'); }, [t]);

  return (
    <section style={{ padding: '0 24px' }}>
      <div className="rail" style={{ maxWidth: 1240, margin: '0 auto', padding: '120px clamp(20px, 4vw, 56px) 160px', display: 'flex', flexDirection: 'column', gap: 28 }}>
        <p className="eyebrow">{t('Page not found')}</p>
        <h1 style={{ margin: 0, fontSize: 'clamp(40px, 5.4vw, 72px)', lineHeight: 1.03, fontWeight: 500, letterSpacing: '-0.038em', textWrap: 'balance' }}>{t('This page does not exist.')}</h1>
        <p style={{ margin: 0, maxWidth: 560, fontSize: 18, lineHeight: 1.6, color: 'var(--ink-2)' }}>{t('The address may be mistyped, or the page may have moved.')}</p>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12 }}>
          <Link className="btn-p" to="/" style={button}>{t('Go to the home page')}</Link>
          <a className="btn-s" href={DOCS_URL} style={button}>{t('Read the docs')}</a>
        </div>
      </div>
    </section>
  );
}
