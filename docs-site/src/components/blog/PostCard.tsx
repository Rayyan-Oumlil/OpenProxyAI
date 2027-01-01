import React, {useState} from 'react';
import Link from '@docusaurus/Link';
import useBaseUrl from '@docusaurus/useBaseUrl';

import {formatDay, topicName} from './topics';

export interface Card {
  slug: string;
  permalink: string;
  title: string;
  description: string;
  date: string;
  minutes: number;
  topic: string;
  cover: string;
  linked: string[];
}

/** A post's picture. The moving version is a second file, shown on hover. */
export function Cover({card, live}: {card: Card; live: boolean}): React.JSX.Element | null {
  const still = useBaseUrl(card.cover);
  if (!card.cover) return null;
  return <img src={live ? still.replace(/\.svg$/, '.live.svg') : still} alt="" loading="lazy" />;
}

export function Meta({card}: {card: Card}): React.JSX.Element {
  return (
    <div className="mt2">
      <b>{topicName(card.topic)}</b>
      <span>{formatDay(card.date)}</span>
    </div>
  );
}

export default function PostCard({card, wide, hidden}: {card: Card; wide?: boolean; hidden?: boolean}): React.JSX.Element {
  const [hot, setHot] = useState(false);
  return (
    <Link className={`pc k-${card.topic}${wide ? ' wd' : ''}`} to={card.permalink} hidden={hidden} onMouseEnter={() => setHot(true)} onMouseLeave={() => setHot(false)}>
      <div className="tx">
        <Meta card={card} />
        <h3>{card.title}</h3>
        <p>{card.description}</p>
      </div>
      <Cover card={card} live={hot} />
    </Link>
  );
}
