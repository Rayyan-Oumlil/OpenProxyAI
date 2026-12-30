import { CALENDLY_URL, DOCS_URL } from '../lib/links';
import { useT } from '../i18n/language';

export default function FinalCtaSection() {
  const t = useT();
  return (
    <section id="contact" aria-labelledby="contact-title" data-section="contact" style={{ padding: '0 24px 24px', borderTop: '1px solid var(--line)', background: '#fff', scrollMarginTop: 110 }}>
      <div className="rail" style={{ maxWidth: 1240, margin: '0 auto', padding: '24px clamp(10px, 2vw, 24px)' }}>
        <div style={{ position: 'relative', borderRadius: 28, padding: 'clamp(40px, 7vw, 104px) clamp(24px, 5vw, 72px)', background: 'linear-gradient(180deg, #e2ecf1 0%, #eef4f7 100%)', overflow: 'clip' }}>
          <div className="blob" aria-hidden="true" style={{ position: 'absolute', top: -200, right: -60, width: 560, height: 560, borderRadius: 999, background: '#cfdfe8', filter: 'blur(80px)', opacity: 0.9 }} />
          <div className="blob b2" aria-hidden="true" style={{ position: 'absolute', bottom: -260, left: '10%', width: 520, height: 520, borderRadius: 999, background: '#ece8de', filter: 'blur(90px)', opacity: 0.9 }} />
          <div className="dots" aria-hidden="true" style={{ position: 'absolute', inset: 0, backgroundImage: 'radial-gradient(#a9bcc7 1px, transparent 1.4px)', backgroundSize: '22px 22px', opacity: 0.6, WebkitMaskImage: 'radial-gradient(ellipse at 85% 50%, #000 0%, transparent 60%)', maskImage: 'radial-gradient(ellipse at 85% 50%, #000 0%, transparent 60%)', pointerEvents: 'none' }} />
          <div style={{ position: 'relative', display: 'flex', flexDirection: 'column', gap: 32, alignItems: 'flex-start' }}>
            <h2 id="contact-title" style={{ margin: 0, maxWidth: 860, fontSize: 'clamp(34px, 4.4vw, 60px)', lineHeight: 1.04, fontWeight: 500, letterSpacing: '-0.035em', textWrap: 'balance' }}>{t('See a risky request stopped, with your own rules.')}</h2>
            <p style={{ margin: 0, maxWidth: 620, fontSize: 18, color: 'var(--ink-2)', textWrap: 'pretty' }}>{t('We will walk your security and compliance team through it: setting a rule, watching it apply, and opening the record it leaves behind.')}</p>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12 }}>
              <a className="btn-p" href={CALENDLY_URL} target="_blank" rel="noopener noreferrer" data-track="cta_book_demo" style={{ fontSize: 16, padding: '0 24px', minHeight: 48 }}>{t('Book a demo')}</a>
              <a className="btn-s" href={DOCS_URL} target="_blank" rel="noopener noreferrer" style={{ fontSize: 16, padding: '0 24px', minHeight: 48 }}>{t('Read the documentation')}</a>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
