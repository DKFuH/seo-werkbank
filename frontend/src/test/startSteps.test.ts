import { describe, expect, it } from "vitest";
import { type Candidate, type Priorities, startSteps } from "../lib/startSteps";

const item = (key: string, kind = "setup", urgency = "setup"): Candidate =>
  ({ key, kind, urgency, title: key, description: "", source: { label: "", href: "/" } });
const data = (over: Partial<Priorities> = {}): Priorities => ({ recommended: null, queue: [], prerequisites: [], hidden: [], ...over });
const states = (hasSite: boolean, d?: Priorities) => startSteps(hasSite, d).map((step) => step.state);

describe("startSteps", () => {
  it("leaves everything open without a website", () => {
    expect(states(false)).toEqual(["open", "open", "open", "open", "open"]);
  });

  it("does not count the findings as decided before the first crawl", () => {
    expect(states(true, data({ prerequisites: [item("setup:crawl"), item("setup:gsc")] })))
      .toEqual(["done", "open", "open", "open", "done"]);
  });

  it("marks hidden prerequisites as skipped, not done", () => {
    expect(states(true, data({ hidden: [item("setup:gsc")] }))).toEqual(["done", "done", "skipped", "done", "done"]);
  });

  it("keeps step 4 open while a critical audit finding is undecided", () => {
    expect(states(true, data({ queue: [item("audit:1:x", "audit", "now")] }))[3]).toBe("open");
    expect(states(true, data({ queue: [item("alert:1", "monitoring", "now")] }))[3]).toBe("done");
  });
});
