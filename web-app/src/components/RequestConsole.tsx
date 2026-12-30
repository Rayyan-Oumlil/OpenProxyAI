import { useCallback, useEffect, useRef, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import { entities, redactSegments } from '../lib/piiDetect';
import type { PiiKind, Segment } from '../lib/piiDetect';
import { useT } from '../i18n/language';

/** `start` is what the moving label says before the checkpoint, `label` what it says after. */
export interface FlowRequest { blocked: boolean; start: string; label: string }
export type PlayFlow = (request: FlowRequest, onVerdict: () => void) => void;

interface Verdict { id: string; blocked: boolean; kinds: PiiKind[]; segments: Segment[] }
type AuditState = { phase: 'idle' } | { phase: 'checking' } | { phase: 'done'; verdict: Verdict };

const KIND_NAMES: Record<PiiKind, string> = { email: 'Email address', ssn: 'Social Security number', payment_card: 'Payment card number' };

const icon = (children: ReactNode) => (
  <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">{children}</svg>
);

const SAMPLES = [
  { tab: 'Customer SSN', text: 'Summarize the claim for policyholder 123-45-6789', icon: icon(<><circle cx="8" cy="5.5" r="2.5" /><path d="M3 14c0-2.8 2.2-4.5 5-4.5s5 1.7 5 4.5" /></>) },
  { tab: 'Card number', text: 'Refund the card 4111 1111 1111 1111', icon: icon(<><rect x="2" y="3.5" width="12" height="9" rx="2" /><path d="M2 7h12" /></>) },
  { tab: 'Rewrite', text: 'Make this reply friendlier', icon: icon(<path d="M3 13l1-3.5L11 2.5 13.5 5l-7 7z" />) },
];

function RecordBody({ state }: { state: AuditState }) {
  const t = useT();
  if (state.phase === 'idle') return <span className="muted">{t('Audit record: send a request to write the first line.')}</span>;
  if (state.phase === 'checking') return <div className="head"><span className="badge wait">{t('Checking')}</span></div>;
  const { id, blocked, kinds, segments } = state.verdict;
  return (
    <>
      <div className="head"><span className={`badge ${blocked ? 'stop' : 'ok'}`}>{t(blocked ? 'Stopped' : 'Allowed')}</span><span className="muted">{id}</span></div>
      <div className="body">
        {segments.map((s, i) => (s.redacted ? <span key={i} className="redact">{t('REDACTED')}</span> : <span key={i}>{s.text}</span>))}
      </div>
      <div className="meta">
        <span className="muted">{t('found ')}<b>{blocked ? kinds.map(k => t(KIND_NAMES[k])).join(', ') : t('nothing sensitive')}</b></span>
        <span className="muted">{t('reached the model ')}<b>{t(blocked ? 'no' : 'yes')}</b></span>
      </div>
    </>
  );
}

/** A scripted sample: the detector runs in the browser and nothing typed here leaves it. */
export default function RequestConsole({ play }: { play: PlayFlow }) {
  const t = useT();
  const [text, setText] = useState('');
  const [sent, setSent] = useState('');
  const [state, setState] = useState<AuditState>({ phase: 'idle' });
  const latest = useRef(0);
  const written = useRef(0);
  const touched = useRef(false);

  const send = useCallback((value: string) => {
    if (!value.trim()) return;
    const kinds = entities(value);
    const blocked = kinds.length > 0;
    const segments = redactSegments(value);
    const turn = (latest.current += 1);
    setSent(value);
    setState({ phase: 'checking' });
    play({ blocked, start: t('request'), label: t(blocked ? KIND_NAMES[kinds[0]] : 'clean') }, () => {
      if (turn !== latest.current) return; // a newer request replaced this one
      written.current += 1;
      setState({ phase: 'done', verdict: { id: `${t('Sample')} ${String(written.current).padStart(4, '0')}`, blocked, kinds, segments } });
    });
  }, [play, t]);

  // One sample runs by itself so the diagram shows what it does, unless the visitor got there first.
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const timer = window.setTimeout(() => { if (!touched.current) send(t(SAMPLES[0].text)); }, 1800);
    return () => window.clearTimeout(timer);
  }, [send, t]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    touched.current = true;
    send(text);
  };

  return (
    <div className="console">
      <div className="tabs" role="group" aria-label={t('Sample requests')}>
        {SAMPLES.map(s => ({ ...s, text: t(s.text) })).map(s => (
          <button key={s.tab} type="button" aria-pressed={sent === s.text} onClick={() => { touched.current = true; setText(s.text); send(s.text); }}>
            {s.icon}{t(s.tab)}
          </button>
        ))}
      </div>
      <form onSubmit={submit}>
        {state.phase === 'checking' && <span className="beam" aria-hidden="true" />}
        {/* No name attribute: a submit before the page is interactive must not put the text in the URL. */}
        <input aria-label={t('Type a request')} placeholder={t('Type a request…')} autoComplete="off" maxLength={200} value={text} onFocus={() => { touched.current = true; }} onChange={e => setText(e.target.value)} />
        <button className="go" aria-label={t('Send request')} data-track="demo_send">{icon(<path d="M8 13V3.5M4 7l4-4 4 4" />)}</button>
      </form>
      <div className="receipt" data-testid="audit-record" aria-live="polite"><RecordBody state={state} /></div>
      <p className="note">{icon(<><rect x="3.5" y="7" width="9" height="6.5" rx="1.5" /><path d="M5.5 7V5a2.5 2.5 0 015 0v2" /></>)}{t('Simulated sample rule. Stays in your browser.')}</p>
    </div>
  );
}
