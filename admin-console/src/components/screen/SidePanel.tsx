import type { ReactNode } from "react";

import { Sheet, SheetBody, SheetContent, SheetHeader, SheetTitle } from "../ui/sheet";

interface SidePanelProps {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
}

/** What a table row opens: the list stays where it was, behind it. */
export function SidePanel({ open, onClose, title, children }: SidePanelProps) {
  return (
    <Sheet open={open} onOpenChange={(next) => (next ? undefined : onClose())}>
      <SheetContent aria-describedby={undefined}>
        <SheetHeader>
          <SheetTitle>{title}</SheetTitle>
        </SheetHeader>
        <SheetBody className="side-panel__body">{children}</SheetBody>
      </SheetContent>
    </Sheet>
  );
}
