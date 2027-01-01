import {useEffect, useRef, useState} from 'react';

/** Copies text and says so for a moment. `label` is what the button shows. */
export function useCopy(idle = 'Copy'): {label: string; copy: (text: string) => void} {
  const [label, setLabel] = useState(idle);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  const say = (next: string) => {
    setLabel(next);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setLabel(idle), 1600);
  };
  return {
    label,
    copy: (text) => {
      navigator.clipboard.writeText(text).then(
        () => say('Copied'),
        () => say('Copy failed'),
      );
    },
  };
}
