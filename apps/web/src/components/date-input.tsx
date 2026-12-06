import { useRef, useState, type InputHTMLAttributes } from "react";
import { useTranslation } from "react-i18next";

import { parseDate, toDisplay } from "@/lib/dates";
import { cn } from "@/lib/utils";

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "value" | "defaultValue" | "onChange"> & {
  /** The date as ISO text ("2026-03-09"), or "" for none. */
  value: string;
  /** Called with the new ISO date ("" when cleared), shaped like an input event so `e.target.value` works. */
  onChange: (e: { target: { value: string } }) => void;
};

/**
 * A date field that always reads day first (09/03/2026), whatever the browser's own date format, in English and
 * Arabic. Type a date, or use the calendar button. It hands out ISO dates, so nothing downstream changes.
 */
export function DateInput({ value, onChange, className, min, max, disabled, ...rest }: Props) {
  const { t } = useTranslation();
  const [text, setText] = useState<string | null>(null);
  const picker = useRef<HTMLInputElement | null>(null);
  const shown = text ?? toDisplay(value);
  const invalid = text !== null && text.trim() !== "" && parseDate(text) === null;

  function type(raw: string) {
    setText(raw);
    if (raw.trim() === "") {
      if (value !== "") onChange({ target: { value: "" } });
      return;
    }
    const iso = parseDate(raw);
    if (iso !== null && iso !== value) onChange({ target: { value: iso } });
  }

  function openCalendar() {
    // The browser's own calendar, borrowed for the moment: it picks a date and is thrown away.
    const el = document.createElement("input");
    el.type = "date";
    el.value = value;
    if (typeof min === "string") el.min = min;
    if (typeof max === "string") el.max = max;
    el.style.cssText =
      "position:fixed;opacity:0;pointer-events:none;inset-block-start:0;inset-inline-start:0";
    const done = () => el.remove();
    el.addEventListener("change", () => {
      setText(null);
      onChange({ target: { value: el.value } });
      done();
    });
    el.addEventListener("blur", done);
    document.body.appendChild(el);
    picker.current = el;
    try {
      el.showPicker();
    } catch {
      done(); // a browser without showPicker: the typed date is still there
    }
  }

  return (
    <div className="relative">
      <input
        {...rest}
        type="text"
        inputMode="numeric"
        dir="ltr"
        autoComplete="off"
        disabled={disabled}
        placeholder={t("date.placeholder")}
        aria-invalid={invalid || rest["aria-invalid"] || undefined}
        className={cn(className, "pe-11 text-start tabular-nums")}
        value={shown}
        onChange={(e) => type(e.target.value)}
        onBlur={(e) => {
          setText(null);
          rest.onBlur?.(e);
        }}
      />
      <button
        type="button"
        tabIndex={-1}
        disabled={disabled}
        aria-label={t("date.pick")}
        onClick={openCalendar}
        className="absolute inset-y-0 end-1.5 my-auto grid size-8 place-items-center rounded-full text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-50"
      >
        <svg
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden
        >
          <rect x="3" y="5" width="18" height="16" rx="3" />
          <path d="M3 10h18M8 3v4M16 3v4" />
        </svg>
      </button>
    </div>
  );
}
