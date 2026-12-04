import { createPortal } from "react-dom";
import type { ReactNode } from "react";

/**
 * A slip that exists only on paper: it is rendered straight under <body> and the print stylesheet hides
 * everything else, so the system print dialog prints just this (see `.print-sheet` in index.css).
 */
export function PrintSheet({
  label,
  kind = "slip",
  children,
}: {
  label: string;
  /** A slip is a narrow receipt-roll page; labels set their own page size (a named page in the print CSS). */
  kind?: "slip" | "labels";
  children: ReactNode;
}) {
  return createPortal(
    <div
      className={kind === "labels" ? "print-sheet print-sheet--labels" : "print-sheet"}
      aria-label={label}
      dir="auto"
    >
      {children}
    </div>,
    document.body,
  );
}
