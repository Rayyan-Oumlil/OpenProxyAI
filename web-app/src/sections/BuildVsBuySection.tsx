import Section from '../components/Section';
import { docsPage } from '../lib/links';
import { useT } from '../i18n/language';

const ROWS = [
  { item: 'Working with many AI providers', build: 'Each provider’s quirks, keys and outages', have: 'Included, over a hundred providers' },
  { item: 'Detecting and blocking sensitive data', build: 'Detectors, evasion testing, tuning, explanations', have: 'Included' },
  { item: 'A permanent audit record and exports', build: 'Storage, retention, access control, security-tool integration', have: 'Included, with monitoring export' },
  { item: 'Budgets and limits by team', build: 'Counters, checks before each request, reporting', have: 'Included' },
  { item: 'Control of AI agent tools', build: 'Approval, locking, screening, per-team access', have: 'Included' },
  { item: 'Keeping up as provider APIs change', build: 'Your team, indefinitely', have: 'Shared with the open-source project' },
];

export default function BuildVsBuySection() {
  const t = useT();
  return (
    <Section id="build-vs-buy" label="Build or adopt" title={<>{t('What this replaces ')}<em>{t('on your roadmap.')}</em></>}>
      <div className="tbl-scroll">
        <table className="tbl">
          <thead>
            <tr><th scope="col">{t('Capability')}</th><th scope="col">{t('If you build it')}</th><th scope="col">{t('With OpenProxyAI')}</th></tr>
          </thead>
          <tbody>
            {ROWS.map(r => (
              <tr key={r.item}><td>{t(r.item)}</td><td>{t(r.build)}</td><td style={{ color: 'var(--ink)' }}>{t(r.have)}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">
        {t('For a longer treatment, read')}{' '}
        <a href={docsPage('/blog/build-vs-buy-llm-gateway')} target="_blank" rel="noopener noreferrer" style={{ color: 'var(--ink)' }}>{t('Build vs. buy an LLM gateway →')}</a>
      </p>
    </Section>
  );
}
