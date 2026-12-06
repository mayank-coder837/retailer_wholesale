import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeAll, describe, expect, it } from "vitest";

import { DateInput } from "@/components/date-input";
import { initI18n } from "@/i18n";
import { parseDate, toDisplay } from "@/lib/dates";

function Harness({ start = "" }: { start?: string }) {
  const [value, setValue] = useState(start);
  return (
    <>
      <label>
        Joined
        <DateInput value={value} onChange={(e) => setValue(e.target.value)} />
      </label>
      <output data-testid="iso">{value}</output>
    </>
  );
}

describe("dates are written day first", () => {
  beforeAll(async () => {
    await initI18n();
  });

  it("reads day first in any of the usual separators, and still takes ISO", () => {
    expect(parseDate("09/03/2026")).toBe("2026-03-09");
    expect(parseDate("9-3-2026")).toBe("2026-03-09");
    expect(parseDate("9.3.2026")).toBe("2026-03-09");
    expect(parseDate("2026-03-09")).toBe("2026-03-09");
    expect(parseDate("31/02/2026")).toBeNull(); // not a real day
    expect(parseDate("03/09")).toBeNull();
    expect(toDisplay("2026-03-09")).toBe("09/03/2026");
    expect(toDisplay("")).toBe("");
  });

  it("shows the value as dd/mm/yyyy and hands out an ISO date when a date is typed", async () => {
    render(<Harness start="2026-12-04" />);
    const box = screen.getByLabelText("Joined");
    expect(box).toHaveValue("04/12/2026");

    await userEvent.clear(box);
    expect(screen.getByTestId("iso")).toHaveTextContent("");
    await userEvent.type(box, "9/3/2026");
    expect(screen.getByTestId("iso")).toHaveTextContent("2026-03-09");
    await userEvent.tab();
    expect(box).toHaveValue("09/03/2026");
  });

  it("keeps the old date when what was typed is not a date, and says so while typing", async () => {
    render(<Harness start="2026-12-04" />);
    const box = screen.getByLabelText("Joined");
    await userEvent.clear(box);
    await userEvent.type(box, "31/02/2026");
    expect(box).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByTestId("iso")).toHaveTextContent("");
    await userEvent.tab();
    expect(box).toHaveValue("");
  });
});
