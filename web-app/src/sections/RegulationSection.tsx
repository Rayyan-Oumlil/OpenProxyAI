import Section from '../components/Section';
import { docsPage } from '../lib/links';
import { useT } from '../i18n/language';

const TOPICS = [
  { title: 'EU AI Act', text: 'Article 12 asks high-risk systems to record events automatically. The record OpenProxyAI keeps helps you document what your AI did. It does not by itself make a system compliant.', href: docsPage('/blog/eu-ai-act-for-engineers'), label: 'EU AI Act for engineers' },
  { title: 'Quebec Law 25', text: 'Before personal information leaves Quebec, a privacy impact assessment is required. Sensitivity levels and region settings help you control and show where prompts go.', href: docsPage('/blog/quebec-law-25-ai-providers'), label: 'Law 25 and AI providers' },
  { title: 'HIPAA', text: 'Policy templates and response redaction help you build the technical controls. The legal obligations stay with you and your agreements with each provider.', href: docsPage('/blog/hipaa-and-llms'), label: 'HIPAA and LLMs' },
];

export default function RegulationSection() {
  const t = useT();
  return (
    <Section id="regulation" label="Regulation" title={<>{t('Rules you may face, ')}<em>{t('and what helps.')}</em></>} aside="general information, not legal advice">
      <div className="grid-3">
        {TOPICS.map(item => (
          <div key={item.title} className="opa-card" style={{ padding: 20, display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div style={{ color: 'var(--ink)', fontSize: 13.5, fontWeight: 500 }}>{t(item.title)}</div>
            <p style={{ margin: 0, fontFamily: 'var(--sans)', fontSize: 14, lineHeight: 1.6, color: 'var(--ink-2)', flex: 1 }}>{t(item.text)}</p>
            <a href={item.href} target="_blank" rel="noopener noreferrer" style={{ color: 'var(--ink)', fontSize: 12.5, textDecoration: 'none' }}>{t(item.label)} →</a>
          </div>
        ))}
      </div>
    </Section>
  );
}
