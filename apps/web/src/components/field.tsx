import { useId, type ReactNode } from "react";

import { cn } from "@/lib/utils";

export const inputClass =
  "h-10 w-full rounded-full border bg-card px-4 text-sm outline-none transition-[box-shadow,border-color,background-color] duration-200 focus-visible:ring-2 focus-visible:ring-ring aria-[invalid=true]:border-destructive";

/** For a button beside fields in a top-aligned row: drops it by one label line, level with the inputs.
 * Rows of fields align to the top (``items-start``), so a hint or error under one field moves nothing else. */
export const besideField = "sm:mt-6";

/** A labelled control with an optional hint and error, wired for screen readers. */
export function Field({
  label,
  hint,
  error,
  children,
  className,
}: {
  label: string;
  hint?: string;
  error?: string | null;
  className?: string;
  children: (props: { id: string; "aria-invalid": boolean; "aria-describedby"?: string }) => ReactNode;
}) {
  const id = useId();
  const describedBy = error ? `${id}-error` : hint ? `${id}-hint` : undefined;
  return (
    <div className={cn("flex flex-col gap-1 text-sm", className)}>
      <label htmlFor={id} className="font-medium">
        {label}
      </label>
      {children({ id, "aria-invalid": Boolean(error), "aria-describedby": describedBy })}
      {error ? (
        <p id={`${id}-error`} className="text-destructive">
          {error}
        </p>
      ) : (
        hint && (
          <p id={`${id}-hint`} className="text-muted-foreground">
            {hint}
          </p>
        )
      )}
    </div>
  );
}
