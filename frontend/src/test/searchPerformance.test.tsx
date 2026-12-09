import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { type Combined, CombinedPanel } from "../pages/SearchPerformance";

const base: Combined = {
  reason: null, note: "Summe zweier Anbieter. Keine eindeutigen Besucher, keine Marktanteile, keine gemeinsame Position.",
  position: null, from: "2026-11-03", to: "2026-11-05", days: 3, missing_days: 0, google_days: 5, bing_days: 3,
  google: { clicks: 30, impressions: 300 }, bing: { clicks: 6, impressions: 60 },
  total: { clicks: 36, impressions: 360, ctr: 0.1 },
};

describe("CombinedPanel", () => {
  it("shows summed clicks and impressions without a position", () => {
    render(<CombinedPanel data={base} />);
    expect(screen.getByText("36")).toBeInTheDocument();
    expect(screen.getByText("360")).toBeInTheDocument();
    expect(screen.queryByText(/Ø Position/)).not.toBeInTheDocument();
    expect(screen.getByText(/Eine gemeinsame Position gibt es nicht/)).toBeInTheDocument();
  });

  it("explains why nothing is shown when the periods do not overlap", () => {
    render(<CombinedPanel data={{ ...base, total: null, google: null, bing: null, days: 0, from: null, to: null,
      reason: "Die Zeiträume von Google und Bing überschneiden sich nicht." }} />);
    expect(screen.getByText(/überschneiden sich nicht/)).toBeInTheDocument();
    expect(screen.queryByText("Klicks")).not.toBeInTheDocument();
  });
});
