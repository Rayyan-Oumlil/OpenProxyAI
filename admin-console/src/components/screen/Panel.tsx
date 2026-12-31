import { useId, type ReactNode } from "react";

import { cn } from "../../lib/utils";

interface PanelProps {
  title?: ReactNode;
  /** A link or small control at the right of the title. */
  action?: ReactNode;
  /** Drop the padding, for panels that hold rows running edge to edge. */
  flush?: boolean;
  className?: string;
  children: ReactNode;
}

export function Panel({ title, action, flush = false, className, children }: PanelProps) {
  const titleId = useId();
  return (
    <section className={cn("panel", flush && "panel--flush", className)} aria-labelledby={title ? titleId : undefined}>
      {title ? (
        <div className="panel__head">
          <h2 id={titleId}>{title}</h2>
          {action}
        </div>
      ) : null}
      {children}
    </section>
  );
}
