import type { ReactNode } from 'react';
import { useT } from '../i18n/language';

interface SectionProps {
  /** Anchor id; also names the heading so the section is a labelled landmark. */
  id: string;
  label: string;
  title: ReactNode;
  aside?: string;
  children: ReactNode;
}

/** The one section shell: a thin-lined rail, a mono eyebrow, a large title and an optional lede on the right. */
export default function Section({ id, label, title, aside, children }: SectionProps) {
  const t = useT();
  return (
    <section id={id} className="sec" aria-labelledby={`${id}-title`} data-section={id}>
      <div className="sec-wrap">
        <div className="rail sec-rail">
          <div className="sec-head">
            <div style={{ flex: '1.4 1 420px', minWidth: 0, display: 'flex', flexDirection: 'column', gap: 20 }}>
              <span className="sec-label">{t(label)}</span>
              <h2 id={`${id}-title`} className="sec-title">{t(title)}</h2>
            </div>
            {aside && <p className="sec-aside">{t(aside)}</p>}
          </div>
          {children}
        </div>
      </div>
    </section>
  );
}
