import { useQuery } from "@tanstack/react-query";
import { Card, EmptyState, ErrorBox, PageHeader, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useSite } from "../lib/context";

type Evidence = { items: { page_url: string; source_links_missing: number;
  claims: { id: number; claim: string; evidence_url: string | null; verified: boolean }[] }[]; method: string };
type Comparison = { items: { id: number; subject_a: string; subject_b: string; criterion: string;
  source_url: string | null; needs_source: boolean; verified: boolean }[]; method: string };
type Asset = { items: { id: number; title: string; purpose: string; audience: string; format: string;
  missing_specifications: string[]; review_checklist: string[] }[]; method: string };

export default function ResearchQuality() {
  const { site } = useSite();
  const root = "/sites/" + site?.id + "/research";
  const evidence = useQuery<Evidence>({ queryKey: ["quality-evidence", site?.id],
    queryFn: () => api.get(root + "/content-evidence"), enabled: !!site });
  const comparisons = useQuery<Comparison>({ queryKey: ["quality-comparison", site?.id],
    queryFn: () => api.get(root + "/comparison-review"), enabled: !!site });
  const assets = useQuery<Asset>({ queryKey: ["quality-assets", site?.id],
    queryFn: () => api.get(root + "/asset-briefs"), enabled: !!site });
  const queries: { isLoading: boolean; error: Error | null }[] = [evidence, comparisons, assets];
  return <div className="space-y-4">
    <PageHeader title="Content-Qualität" description="Nachweise, Vergleiche und Nutzwert-Assets anhand vorhandener Angaben prüfen." />
    {!site && <Card><EmptyState title="Website auswählen" /></Card>}
    {queries.some((q) => q.isLoading) && <Card><Spinner /></Card>}
    {queries.map((q, i) => q.error ? <ErrorBox key={i} error={q.error} /> : null)}
    <Card title="Eigene Aussagen und ihre Nachweise">
      {evidence.data?.items.length === 0 && <EmptyState title="Keine Inhaltsnachweise erfasst" />}
      {evidence.data?.items.map((item) => <div className="mb-3 text-sm" key={item.page_url}>
        <strong className="break-all">{item.page_url}</strong>
        <p className="text-xs text-slate-500">{item.source_links_missing} Aussagen ohne Quellenlink</p>
        {item.claims.map((c) => <p key={c.id}>„{c.claim}“ – {c.evidence_url ? "Quelle angegeben, ungeprüft" : "Quelle fehlt"}</p>)}
      </div>)}
      <p className="text-xs text-slate-500">{evidence.data?.method}</p>
    </Card>
    <Card title="Vergleichsdaten">
      {comparisons.data?.items.length === 0 && <EmptyState title="Keine Produkt- oder Alternativenvergleiche erfasst" />}
      {comparisons.data?.items.map((c) => <p className="mb-2 text-sm" key={c.id}>
        {c.subject_a} / {c.subject_b} – {c.criterion}: {c.needs_source ? "Beleg fehlt" : "Quelle erfasst (nicht verifiziert)"}
      </p>)}
    </Card>
    <Card title="Linkable-Assets: Briefing und Qualitätssicherung">
      {assets.data?.items.length === 0 && <EmptyState title="Noch keine Asset-Briefings" />}
      {assets.data?.items.map((a) => <div className="mb-3 text-sm" key={a.id}>
        <strong>{a.title}</strong> · {a.format}
        <p className="text-xs text-slate-500">Ziel: {a.purpose} · Zielgruppe: {a.audience}</p>
        <p className="text-xs">{a.missing_specifications.length ? "Offene Angaben: " + a.missing_specifications.join(", ")
          : "Pflichtangaben für die Planung vorhanden"}</p>
        <p className="text-xs text-slate-500">QA: {a.review_checklist.join(" · ")}</p>
      </div>)}
      <p className="text-xs text-slate-500">{assets.data?.method}</p>
    </Card>
    <p className="text-xs text-slate-500">Einträge werden im SEO-Research-Workspace angelegt. Diese Ansicht prüft nur, was aus vorhandenen Daten ableitbar ist.</p>
  </div>;
}
