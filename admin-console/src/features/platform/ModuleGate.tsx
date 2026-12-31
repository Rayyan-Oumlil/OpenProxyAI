import type { ReactNode } from "react";

import { EmptyState } from "../../components/EmptyState";
import { isAvailable, type Product } from "../layout/nav";
import { useModules } from "./useModules";

export function ModuleGate({ product, children }: { product: Product; children: ReactNode }) {
  const { has } = useModules();
  if (isAvailable(product.key, has)) return children;

  return (
    <section className="page-wrap">
      <EmptyState title={`${product.name} is not in your plan`} detail="Ask your administrator to add it to your organization." />
    </section>
  );
}
