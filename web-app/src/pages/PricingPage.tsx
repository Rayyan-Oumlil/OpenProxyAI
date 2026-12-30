import { useEffect } from 'react';
import PageHeader from '../components/PageHeader';
import PageCta from '../components/PageCta';
import PricingSection from '../sections/PricingSection';
import PlansTableSection from '../sections/PlansTableSection';
import BuildVsBuySection from '../sections/BuildVsBuySection';
import PricingFaqSection from '../sections/PricingFaqSection';
import { useT } from '../i18n/language';

export default function PricingPage() {
  const t = useT();
  useEffect(() => { document.title = t('Pricing | OpenProxyAI'); }, [t]);

  return (
    <>
      <PageHeader
        secondary={{ label: 'Compare the plans', href: '#plans' }}
        eyebrow="Pricing"
        title={<>{t('Read every line. ')}<span style={{ color: 'var(--soft)' }}>{t('Plans lift limits.')}</span></>}
        description="OpenProxyAI is source-available and free to try and test. Running it in production needs a paid license. The plans below change how many users, keys and days of audit history one deployment allows, plus single sign-on and compliance templates."
      />
      <PricingSection />
      <PlansTableSection />
      <BuildVsBuySection />
      <PricingFaqSection />
      <PageCta title="Get an answer for your organization." body="Tell us how many people and teams you need to cover, and we will come back with the right plan." />
    </>
  );
}
