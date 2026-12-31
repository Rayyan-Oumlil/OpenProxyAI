import type { ReactNode } from "react";

import { Chip } from "../../components/screen/Chip";
import type { Card, ScreenAction } from "./types";

function CardBody({ card }: { card: Card }) {
  return (
    <>
      {card.chip ? (
        <p>
          <Chip tone={card.chip.tone}>{card.chip.text}</Chip>
        </p>
      ) : null}
      {card.lines.map((line) => (
        <p key={line} className="text-muted">
          {line}
        </p>
      ))}
    </>
  );
}

export function CardGrid({ title, cards, renderAction }: { title?: string; cards: Card[]; renderAction: (action: ScreenAction) => ReactNode }) {
  return (
    <section className="stack" aria-label={title ?? "Cards"}>
      {title ? <h2 className="section-title">{title}</h2> : null}
      <div className="card-grid">
        {cards.map((card) => (
          <article key={card.title} className="panel stack" data-selected={card.choice?.selected || undefined}>
            <h3>{card.title}</h3>
            <CardBody card={card} />
            {card.actions ? <div className="row-actions">{card.actions.map(renderAction)}</div> : null}
            {card.choice ? (
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={card.choice.selected} onChange={card.choice.onSelect} aria-label={card.title} />
                {card.choice.selected ? "Chosen" : "Choose"}
              </label>
            ) : null}
          </article>
        ))}
      </div>
    </section>
  );
}
