import Section from '../components/Section';
import { docsPage, repoFile } from '../lib/links';
import { useT } from '../i18n/language';

interface Row {
  claim: string;
  proof: string;
  href: string;
}

const EVIDENCE: Row[] = [
  { claim: 'Requests with sensitive data can be blocked, with a plain explanation for the user', proof: 'Policy documentation', href: docsPage('/core-concepts/policies-and-guardrails') },
  { claim: 'Data is routed by sensitivity and never silently sent to another model', proof: 'Feature list', href: repoFile('docs/features.md') },
  { claim: 'AI agent tools are locked once approved, and changes are blocked until reviewed', proof: 'Agent tools guide', href: docsPage('/guides/mcp-gateway') },
  { claim: 'Your people’s credentials are never passed on to a tool', proof: 'Automated test', href: repoFile('backend/tests/test_mcp_token_isolation.py') },
  { claim: 'Each organization’s data is kept separate at the database level', proof: 'Isolation documentation', href: docsPage('/security/row-level-security') },
  { claim: 'The activity record is append-only: entries are never edited or deleted', proof: 'Audit documentation', href: docsPage('/security/audit-logging') },
  { claim: 'Automated accessibility checks (WCAG 2.1 A/AA) pass on every admin screen', proof: 'Accessibility guide', href: repoFile('docs/guides/accessibility.md') },
  { claim: 'Security controls and how to review them are documented for your reviewers', proof: 'Trust center', href: docsPage('/security/trust-center') },
];

export default function EvidenceSection() {
  const t = useT();
  return (
    <Section id="evidence" label="Evidence" title={<>{t('What we claim, and ')}<em>{t('where you can check it.')}</em></>}>
      <div className="tbl-scroll">
        <table className="tbl">
          <thead>
            <tr><th scope="col">{t('Claim')}</th><th scope="col">{t('Proof')}</th></tr>
          </thead>
          <tbody>
            {EVIDENCE.map(row => (
              <tr key={row.claim}>
                <td>{t(row.claim)}</td>
                <td><a href={row.href} target="_blank" rel="noopener noreferrer">{t(row.proof)} →</a></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">
        {t('The compliance templates are configurations that help you document your controls.')}
      </p>
    </Section>
  );
}
