// Runs the behaviour written for a design page (web-app/design) on its pre-rendered markup.
// scripts/build-pages.mjs leaves two hints: data-b holds the attributes (or text, under "#") that follow the
// page's state, data-on says which event calls which of the page's handlers.
import { inject, track } from '@vercel/analytics';

type Values = Record<string, unknown>;

export class DCLogic {
  state: Values = {};
  props: Values;
  apply: () => void = () => {};
  constructor(props: Values = {}) {
    this.props = props;
  }
  setState(update: Values | ((state: Values) => Values)): void {
    Object.assign(this.state, typeof update === 'function' ? update(this.state) : update);
    this.apply();
  }
  renderVals(): Values {
    return {};
  }
  componentDidMount(): void {}
}

const fill = (template: string, values: Values): string =>
  template.replace(/{{\s*([\w.]+)\s*}}/g, (_, key: string) => String(values[key] ?? ''));

function bind(page: DCLogic): void {
  const bound = [...document.querySelectorAll<HTMLElement>('[data-b]')].map(
    (element) => [element, Object.entries(JSON.parse(element.dataset.b!) as Record<string, string>)] as const,
  );
  page.apply = () => {
    const values = page.renderVals();
    for (const [element, attributes] of bound) {
      for (const [name, template] of attributes) {
        const next = fill(template, values);
        if (name === '#') {
          if (element.textContent !== next) element.textContent = next;
        } else if (name === 'value' && 'value' in element) {
          if (element.value !== next) element.value = next;
        } else if (element.getAttribute(name) !== next) {
          element.setAttribute(name, next);
        }
      }
    }
  };
  for (const element of document.querySelectorAll<HTMLElement>('[data-on]')) {
    for (const pair of element.dataset.on!.split(' ')) {
      const [type, handler] = pair.split(':');
      const toggles = element instanceof HTMLSelectElement || (element instanceof HTMLInputElement && ['checkbox', 'radio'].includes(element.type));
      const event = type !== 'change' ? type : toggles ? 'change' : 'input';
      element.addEventListener(event, (e) => (page.renderVals()[handler] as ((e: Event) => void) | undefined)?.(e));
    }
  }
  page.apply();
  page.componentDidMount();
}

/** Anonymous, cookie-free: page views, and which call to action is used. */
function measure(): void {
  inject();
  const actions: [string, string][] = [
    ['calendly.com/', 'book_demo'],
    ['/demo', 'live_demo'],
    ['github.com/', 'github'],
    ['docs.openproxyai.com', 'docs'],
    ['/fichiers/registre-ia', 'register_download'],
  ];
  document.addEventListener('click', (event) => {
    const link = event.target instanceof Element ? event.target.closest('a') : null;
    const name = actions.find(([part]) => link?.href.includes(part))?.[1];
    if (name) track(name, { page: location.pathname });
  });
}

export function mount(Page?: new () => DCLogic): void {
  if (Page) bind(new Page());
  measure();
}
