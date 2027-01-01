import {useEffect, useState} from 'react';

/** The last heading that has passed under the header. */
export function useActiveHeading(ids: readonly string[]): string {
  const [active, setActive] = useState('');
  const key = ids.join(' ');
  useEffect(() => {
    const spy = () => {
      const passed = key.split(' ').filter((id) => {
        const heading = document.getElementById(id);
        return heading && heading.getBoundingClientRect().top < 140;
      });
      setActive(passed.at(-1) ?? '');
    };
    spy();
    window.addEventListener('scroll', spy, {passive: true});
    return () => window.removeEventListener('scroll', spy);
  }, [key]);
  return active;
}
