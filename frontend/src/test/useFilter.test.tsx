import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useFilter } from "../components/ui";

const rows = Array.from({ length: 12 }, (_, i) => ({ url: `/seite-${i}`, severity: i === 11 ? "critical" : "low", tags: [`t${i}`] }));

function List({ items = rows, onChange }: { items?: typeof rows; onChange?: () => void }) {
  const [filtered, box] = useFilter(items, onChange);
  return <>{box}<ul>{filtered.slice(0, 5).map((r) => <li key={r.url}>{r.url}</li>)}</ul></>;
}

const type = (value: string) => {
  fireEvent.change(screen.getByRole("textbox", { name: "Liste filtern…" }), { target: { value } });
  act(() => { vi.advanceTimersByTime(300); });
};

describe("useFilter", () => {
  afterEach(() => { vi.useRealTimers(); });

  it("searches all rows, including German labels and nested values, and reports the change", () => {
    vi.useFakeTimers();
    const onChange = vi.fn();
    render(<List onChange={onChange} />);
    type("kritisch");
    expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual(["/seite-11"]);
    expect(onChange).toHaveBeenCalled();
    type("t10");
    expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual(["/seite-10"]);
  });

  it("stays out of the way for short lists", () => {
    render(<List items={rows.slice(0, 10)} />);
    expect(screen.queryByRole("textbox")).toBeNull();
  });
});
