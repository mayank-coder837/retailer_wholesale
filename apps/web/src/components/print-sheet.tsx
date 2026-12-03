import { createPortal } from "react-dom";
import type { ReactNode } from "react";

/**
 * A slip that exists only on paper: it is rendered straight under <body> and the print stylesheet hides
 * everything else, so the system print dialog prints just this (see `.print-sheet` in index.css).
 */
export function PrintSheet({ label, children }: { label: string; children: ReactNode }) {
  return createPortal(
    <div className="print-sheet" aria-label={label} dir="auto">
      {children}
    </div>,
    document.body,
  );
}
