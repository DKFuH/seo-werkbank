/** The guided start on the dashboard, derived from the saved priorities of a site. */
export type Candidate = { key: string; kind: string; urgency: string; title: string; description: string; source: { label: string; href: string } };
export type Priorities = { recommended: Candidate | null; queue: Candidate[]; prerequisites: Candidate[]; hidden: Candidate[] };
export type Step = { title: string; why: string; href: string; action: string; state: "done" | "skipped" | "open" };

export function startSteps(hasSite: boolean, data?: Priorities): Step[] {
  // A dismissed or snoozed prerequisite is still missing: "skipped", never "done".
  const setup = (key: string): Step["state"] => {
    if (!hasSite || !data) return "open";
    if (data.hidden.some((item) => item.key === key)) return "skipped";
    return data.prerequisites.some((item) => item.key === key) ? "open" : "done";
  };
  const crawl = setup("setup:crawl");
  const urgent = data?.queue.some((item) => item.kind === "audit" && item.urgency === "now");
  return [
    { title: "Website anlegen", why: "Alle Auswertungen gehören zu einer Website.",
      href: "/sites", action: "Website hinzufügen", state: hasSite ? "done" : "open" },
    { title: "Ersten Crawl starten", why: "Die Werkbank liest deine Seiten und findet technische Fehler.",
      href: "/crawler", action: "Zum Crawler", state: crawl },
    { title: "Search-Console-Daten holen", why: "Sie zeigen, mit welchen Suchbegriffen Google dich anzeigt.",
      href: "/search-console", action: "Daten verbinden", state: setup("setup:gsc") },
    { title: "Wichtigste Befunde entscheiden", why: "Lege für jeden kritischen Fehler eine Maßnahme an oder verwirf ihn.",
      href: "/priorities", action: "Befunde ansehen", state: crawl !== "done" ? crawl : urgent ? "open" : "done" },
    { title: "Erfolg beobachten", why: "Ein Monitor meldet Ausfälle und Veränderungen von selbst.",
      href: "/monitoring", action: "Monitor anlegen", state: setup("setup:monitoring") },
  ];
}
