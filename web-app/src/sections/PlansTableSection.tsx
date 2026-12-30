import Section from '../components/Section';
import { PLANS, yesNo } from '../lib/plans';
import { useT } from '../i18n/language';

const cap = (s: string): string => s.charAt(0).toUpperCase() + s.slice(1);

export default function PlansTableSection() {
  const t = useT();
  const rows: Array<[string, (p: (typeof PLANS)[number]) => string]> = [
    ['Users', p => t(p.users)],
    ['Access keys', p => t(p.keys)],
    ['Days of audit history', p => p.retention.replace(' days', '')],
    ['Personal-data settings and compliance templates', p => t(cap(yesNo(p.pii)))],
    ['Single sign-on and user provisioning', p => t(cap(yesNo(p.sso)))],
    ['Price', p => `${t(p.price)} ${t(p.period)}`],
  ];
  return (
    <Section id="compare-plans" label="Plans in detail" title="What each plan includes." aside="Everything not listed here is the same on every plan.">
      <div className="tbl-scroll">
        <table className="tbl">
          <thead>
            <tr><th scope="col">{t('What is included')}</th>{PLANS.map(p => <th key={p.name} scope="col">{t(p.name)}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map(([label, f]) => (
              <tr key={label}><td>{t(label)}</td>{PLANS.map(p => <td key={p.name}>{f(p)}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
    </Section>
  );
}
