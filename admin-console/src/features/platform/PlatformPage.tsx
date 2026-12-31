import { useId } from "react";
import { Link } from "react-router-dom";

import { PageHeader } from "../../components/ui/PageHeader";
import { visibleProducts, type Product } from "../layout/nav";
import { CATALOG, STATUS_LABELS, type CatalogEntry } from "./catalog";
import { useModules } from "./useModules";

function ModuleCard({ entry, product, locked }: { entry: CatalogEntry; product: Product; locked: boolean }) {
  const titleId = useId();
  return (
    <article className="surface-panel module-card" aria-labelledby={titleId}>
      <h2 id={titleId} className="section-title">
        <Link to={product.home} className="panel-head__link">{product.name}</Link>
      </h2>
      <p>{entry.summary}</p>
      <p className="module-card__status">
        <span>{STATUS_LABELS[entry.status]}</span>
        {locked && entry.status !== "planned" ? <span>Not in your plan</span> : null}
      </p>
    </article>
  );
}

export function PlatformPage() {
  const { has } = useModules();
  return (
    <section className="page-wrap">
      <PageHeader title="Platform" description="One gateway, and the modules built on it." />
      <div className="module-grid">
        {CATALOG.map((entry) => {
          const product = visibleProducts().find((p) => p.key === entry.key);
          return product ? <ModuleCard key={entry.key} entry={entry} product={product} locked={!has(entry.key)} /> : null;
        })}
      </div>
    </section>
  );
}
