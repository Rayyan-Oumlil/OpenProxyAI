import type { ReactNode } from "react";
import { Navigate, useParams } from "react-router-dom";

import { DlpOverview } from "../dlp/DlpOverview";
import { FoundryOverview } from "../foundry/FoundryOverview";
import { IntelligenceOverview } from "../intelligence/IntelligenceOverview";
import { visibleProducts } from "../layout/nav";

const OVERVIEWS: Partial<Record<string, () => ReactNode>> = {
  dlp: DlpOverview,
  conversation_intelligence: IntelligenceOverview,
  knowledge_foundry: FoundryOverview,
};

export function ProductHome() {
  const { productKey } = useParams();
  const product = visibleProducts().find((p) => p.key === productKey);
  if (!product) return <Navigate to="/" replace />;
  // Some modules open on a page of their own rather than on an overview.
  if (product.home !== `/p/${product.key}`) return <Navigate to={product.home} replace />;
  const Overview = OVERVIEWS[product.key];
  return Overview ? <Overview /> : <Navigate to="/" replace />;
}
