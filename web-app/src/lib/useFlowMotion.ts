import { useCallback, useEffect, useRef } from 'react';
import type { RefObject } from 'react';
import type { PlayFlow } from '../components/RequestConsole';
import { wirePath } from './flowGeometry';
import type { DestId, SourceId } from './flowGeometry';

const SOURCES: readonly SourceId[] = ['people', 'apps', 'agents'];
const INK = '#1c1b18';
const OK = '#1f7a54';
const STOP = '#b3361f';

interface Engine { play: PlayFlow; destroy: () => void }

async function createEngine(root: HTMLElement, isDisposed: () => boolean): Promise<Engine | null> {
  const [{ gsap }, { MotionPathPlugin }] = await Promise.all([import('gsap'), import('gsap/MotionPathPlugin')]);
  if (isDisposed()) return null;
  gsap.registerPlugin(MotionPathPlugin);

  const one = <T extends Element>(selector: string): T => {
    const el = root.querySelector<T>(selector);
    if (!el) throw new Error(`flow diagram: missing ${selector}`);
    return el;
  };
  const diagram = one<HTMLElement>('[data-flow]');
  const gate = one<HTMLElement>('[data-flow-gate]');
  const tile = one<SVGRectElement>('[data-flow-tile]');
  const shock = one<HTMLElement>('[data-flow-shock]');
  const packet = one<HTMLElement>('[data-flow-packet]');
  const node = (id: SourceId | DestId) => one<HTMLElement>(`[data-node="${id}"]`);
  const path = (id: SourceId | DestId) => wirePath(id, diagram.clientWidth, diagram.clientHeight);

  const timers = new Set<number>();
  // The chips already bob with a CSS animation that owns `transform`, so a hit uses the separate `scale` property.
  const hit = (id: SourceId | DestId) => {
    const el = node(id);
    el.classList.add('flow-hit');
    timers.add(window.setTimeout(() => el.classList.remove('flow-hit'), 260));
  };

  let ambient: gsap.core.Timeline | undefined;
  let dots: HTMLElement[] = [];
  let run: gsap.core.Timeline | undefined;
  let visible = true;

  const stopAmbient = () => {
    ambient?.kill();
    dots.forEach(dot => dot.remove());
    dots = [];
  };
  const startAmbient = () => {
    stopAmbient();
    ambient = gsap.timeline({ paused: !visible });
    SOURCES.forEach((source, i) => {
      const dot = document.createElement('span');
      dot.className = 'flow-dot';
      dot.dataset.flowDot = source;
      dot.setAttribute('aria-hidden', 'true');
      diagram.append(dot);
      dots.push(dot);
      const to = i % 2 === 0 ? 'models' : 'tools';
      ambient?.add(
        gsap.timeline({ repeat: -1, repeatDelay: 1.1 })
          .set(dot, { xPercent: -50, yPercent: -50, backgroundColor: INK })
          .to(dot, { opacity: 1, duration: 0.2 })
          .to(dot, { motionPath: { path: path(source) }, duration: 1.3, ease: 'power1.in' }, '<')
          .set(dot, { backgroundColor: OK })
          .to(dot, { motionPath: { path: path(to) }, duration: 1.2, ease: 'power1.out' })
          .to(dot, { opacity: 0, duration: 0.2 }, '-=0.2'),
        i * 0.9,
      );
    });
  };

  const reset = () => {
    run?.kill();
    run = undefined;
    gsap.set(packet, { opacity: 0 });
    gsap.set(gate, { x: 0, scale: 1 });
    gsap.set(shock, { opacity: 0 });
    gsap.set(tile, { fill: INK });
  };

  const play: PlayFlow = ({ blocked, start, label }, onVerdict) => {
    reset();
    const dest: DestId = blocked ? 'else' : 'models';
    packet.textContent = start;
    const next = gsap.timeline()
      .set(packet, { xPercent: -50, yPercent: -50, backgroundColor: INK, scale: 1 })
      .add(() => hit('people'))
      .to(packet, { opacity: 1, duration: 0.15 })
      .to(packet, { motionPath: { path: path('people') }, duration: 0.9, ease: 'power2.inOut' }, '<')
      .to(gate, { scale: 0.9, duration: 0.18, yoyo: true, repeat: 1 })
      .add(() => { packet.textContent = label; onVerdict(); })
      .to(packet, { backgroundColor: blocked ? STOP : OK, duration: 0.2 });
    if (blocked) {
      next.to(tile, { fill: STOP, duration: 0.12 }, '<')
        .fromTo(shock, { scale: 1, opacity: 0.9 }, { scale: 2.8, opacity: 0, duration: 0.7, ease: 'power2.out', immediateRender: false }, '<')
        .fromTo(gate, { x: -7 }, { x: 0, duration: 0.5, ease: 'elastic.out(1.4, 0.25)', immediateRender: false }, '<');
    }
    next.to(packet, { motionPath: { path: path(dest) }, duration: 0.8, ease: 'power2.out' }, '+=0.35')
      .add(() => hit(dest), '-=0.15')
      .to(packet, { opacity: 0, scale: 0.6, duration: 0.3 }, '-=0.2')
      .to(tile, { fill: INK, duration: 0.3 }, '+=0.4');
    run = next;
  };

  const seen = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    ambient?.paused(!visible);
  });
  seen.observe(diagram);

  let width = diagram.clientWidth;
  const resized = new ResizeObserver(() => {
    if (diagram.clientWidth === width) return;
    width = diagram.clientWidth;
    run?.progress(1); // finish rather than kill, so a pending verdict is still written
    startAmbient();
  });
  resized.observe(diagram);
  startAmbient();

  return {
    play,
    destroy: () => {
      seen.disconnect();
      resized.disconnect();
      timers.forEach(window.clearTimeout);
      reset();
      stopAmbient();
    },
  };
}

/**
 * Animates the flow diagram inside `root`. The verdict never depends on it: with reduced motion, before GSAP has
 * loaded, or if it fails to load, `play` answers at once and the diagram stays still.
 */
export function useFlowMotion(root: RefObject<HTMLDivElement | null>): PlayFlow {
  const engine = useRef<Engine | null>(null);

  useEffect(() => {
    const element = root.current;
    if (!element || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    let disposed = false;
    createEngine(element, () => disposed)
      // A superseded attempt resolves to null; it must not overwrite the engine of the live one.
      .then(created => { if (disposed) created?.destroy(); else engine.current = created; })
      .catch((error: unknown) => console.error('Flow diagram animation is unavailable', error));
    return () => {
      disposed = true;
      engine.current?.destroy();
      engine.current = null;
    };
  }, [root]);

  return useCallback<PlayFlow>((request, onVerdict) => {
    if (engine.current) engine.current.play(request, onVerdict);
    else onVerdict();
  }, []);
}
