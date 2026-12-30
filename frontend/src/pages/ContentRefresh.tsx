import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { BusinessBadges, BusinessProfileCard, type BusinessSignal } from "../components/BusinessWeighting";
import { Badge, Button, Card, EmptyState, ErrorBox, PageHeader, Select, Spinner, Stat, useFilter } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { useSite } from "../lib/context";
import { fmtInt, fmtNum, fmtPct, shortUrl } from "../lib/format";

type QueryOpportunity = {
  query: string; clicks: number; impressions: number; position: number; ctr: number;
  type: "striking_distance" | "low_ctr"; estimated_extra_clicks: number;
  review_terms: string[]; mentioned_in_body: boolean | null; editorial_action: string;
  business?: BusinessSignal; weighted_extra_clicks?: number;
};
type RefreshPage = {
  url: string; title: string | null; crawl_found: boolean; impressions: number; clicks: number;
  estimated_extra_clicks: number; business_score?: number; queries: QueryOpportunity[];
};
type RefreshResult = {
  has_data: boolean; reason?: string; source?: "api" | "csv"; pages: RefreshPage[];
  start_date?: string | null; end_date?: string | null; unpaired_rows?: number;
  truncated?: boolean; total_pages: number; notes?: string[]; method?: string;
};

export default function ContentRefresh() {
  const { site } = useSite();
  const [days, setDays] = useState(28);
  const [sort, setSort] = useState<"business" | "potential">("business");
  const [copied, setCopied] = useState("");
  const [adopted, setAdopted] = useState<Record<string, number | string>>({});
  const adopt = useMutation({
    mutationFn: (page: RefreshPage) => api.post<{ id: number }>(`/sites/${site!.id}/content-refresh/work`, {
      page_url: page.url,
      queries: page.queries.map((q) => ({
        query: q.query, impressions: q.impressions, position: q.position,
        signals: q.business ? [...q.business.intent_signals, ...q.business.local_signals, ...q.business.priority_signals].slice(0, 12) : [],
      })),
    }),
    onSuccess: (x, page) => setAdopted((a) => ({ ...a, [page.url]: x.id })),
    onError: (e, page) => setAdopted((a) => ({ ...a, [page.url]: errorMessage(e) })),
  });
  const result = useQuery<RefreshResult>({
    queryKey: ["content-refresh", site?.id, days, sort],
    queryFn: () => api.get(`/sites/${site!.id}/content-refresh`, { days, sort }),
    enabled: !!site?.id,
  });
  const d = result.data;
  const [shownPages, pageFilter] = useFilter(d?.pages ?? []);
  const copyBrief = async (page: RefreshPage) => {
    const brief = ["Content-Refresh-Briefing (manuell prüfen)", `URL: ${page.url}`,
      ...page.queries.map((q) => ["", `GSC-Suchanfrage: ${q.query}`,
        `Impressionen: ${q.impressions}; Klicks: ${q.clicks}; Ø Position: ${q.position}`,
        `Hinweis: ${q.editorial_action}`,
        q.business && q.business.weight !== 1 ? `Gewichtung ×${q.business.weight}: ${[...q.business.intent_signals, ...q.business.local_signals, ...q.business.priority_signals].join(", ")}` : "",
        q.review_terms.length ? `Begriffe für Überschriftenprüfung: ${q.review_terms.join(", ")}` : ""].filter(Boolean).join("\n")),
      "", "Keine automatisch erstellten Artikeltexte. Prüfe Suchintention, Fakten und bestehende Abschnitte vor Änderungen."].join("\n");
    try {
      await navigator.clipboard.writeText(brief);
      setCopied(page.url);
    } catch {
      setCopied("");
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader title="Content-Refresh" description="Konkrete Seiten aus gemessenen GSC-Suchanfrage-URL-Paaren auswählen und redaktionelle Optimierungen prüfen." />
      <Card title="Auswertungszeitraum">
        <div className="flex flex-wrap items-center gap-3">
          <Select aria-label="GSC-Zeitraum" value={days} onChange={(e) => setDays(Number(e.target.value))} className="max-w-48">
            {[7, 14, 28, 56, 90, 180].map((n) => <option key={n} value={n}>{n} Tage</option>)}
          </Select>
          <Select aria-label="Sortierung" value={sort} onChange={(e) => setSort(e.target.value as "business" | "potential")} className="max-w-72">
            <option value="business">Nach Geschäftswert gewichtet</option>
            <option value="potential">Nur nach geschätzten Zusatzklicks</option>
          </Select>
          <span className="text-sm text-slate-500 dark:text-slate-400">{d?.end_date ? `Bis ${d.end_date}` : "Ohne Datumsbezug oder keine Daten"}</span>
        </div>
      </Card>
      {site && <BusinessProfileCard siteId={site.id} />}
      {!site && <Card><EmptyState title="Website auswählen" description="Für Content-Refresh ist eine Website mit GSC-Daten erforderlich." /></Card>}
      {result.isLoading && <Card><Spinner label="GSC-Query-URL-Paare werden ausgewertet…" /></Card>}
      {result.error && <ErrorBox error={result.error} onRetry={() => result.refetch()} />}
      {d && !d.has_data && <Card><EmptyState title="Keine zugeordneten GSC-Daten" description={d.reason ?? "GSC-Daten mit Suchanfrage UND URL importieren oder synchronisieren."} />
        <p className="mt-3 text-sm"><Link to="/search-console" className="font-medium text-brand-700 underline dark:text-brand-300">Zur Search Console</Link></p>
      </Card>}
      {d?.has_data && <>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
          <Stat label="Seiten mit Chancen" value={fmtInt(d.total_pages)} />
          <Stat label="GSC-Quelle" value={d.source === "api" ? "API" : "CSV"} />
          <Stat label="Query-Zeilen ohne URL-Bezug" value={fmtInt(d.unpaired_rows)} />
        </div>
        <Card>
          <p className="text-sm text-slate-600 dark:text-slate-300">Zusatzklicks sind hypothetische CTR-Szenarien, keine Prognosen. Worttreffer im Crawl sind keine semantische Prüfung. Vorschläge ändern keine Inhalte und veröffentlichen nichts.</p>
          {d.notes?.map((note) => <p key={note} className="mt-2 text-sm text-amber-700 dark:text-amber-300">{note}</p>)}
          {d.truncated && <p className="mt-2 text-sm font-medium">Die Analyse ist auf die 10.000 meistgesehenen Query-URL-Paare begrenzt.</p>}
        </Card>
        {d.pages.length === 0 && <Card><EmptyState title="Keine passende Chance gefunden" description="In diesem Zeitraum liegen keine Query-URL-Paare mit mindestens 20 Impressionen und auffälliger Rankingposition oder CTR vor." /></Card>}
        {pageFilter}
        {shownPages.map((page) => <Card key={page.url} title={page.title || shortUrl(page.url, site?.url)}
          description={page.url} actions={<div className="flex flex-wrap gap-2">
            <Button onClick={() => void copyBrief(page)}>{copied === page.url ? "Briefing kopiert" : "Briefing kopieren"}</Button>
            {typeof adopted[page.url] === "number"
              ? <Link to={`/content-proposals?item=${adopted[page.url]}`} className="self-center text-sm font-medium text-brand-700 underline dark:text-brand-300">Aufgabe #{adopted[page.url]} öffnen</Link>
              : <Button variant="primary" loading={adopt.isPending && adopt.variables?.url === page.url} onClick={() => adopt.mutate(page)}>Als Optimierung übernehmen</Button>}
          </div>}>
          {typeof adopted[page.url] === "string" && <p role="alert" className="mb-2 text-sm text-red-600">{adopted[page.url]}</p>}
          <div className="mb-3 flex flex-wrap gap-4 text-sm text-slate-600 dark:text-slate-300">
            <span>{fmtInt(page.impressions)} Impr. (aus Chancen)</span>
            <span>{fmtInt(page.clicks)} Klicks</span>
            <span>+{fmtInt(page.estimated_extra_clicks)} Klicks (Schätzung)</span>
            {sort === "business" && page.business_score != null && <span title="Zusatzklicks × Gewichtung, nur für die Reihenfolge">Gewichtet: {fmtInt(page.business_score)}</span>}
            {!page.crawl_found && <Badge tone="amber">Nicht im letzten Crawl gefunden</Badge>}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[600px] text-left text-sm">
              <thead className="border-b border-slate-200 text-xs text-slate-500 dark:border-slate-700"><tr>
                <th className="py-2 pr-3">Suchanfrage</th><th className="py-2 pr-3">GSC-Daten</th><th className="py-2">Redaktionelle Prüfung</th>
              </tr></thead>
              <tbody>{page.queries.map((q) => <tr key={q.query} className="border-b border-slate-100 align-top dark:border-slate-800">
                <td className="py-2 pr-3 font-medium">{q.query}<div className="mt-1"><span className="flex flex-wrap gap-1"><Badge tone={q.type === "low_ctr" ? "purple" : "blue"}>{q.type === "low_ctr" ? "CTR prüfen" : "Position 4–20"}</Badge><BusinessBadges business={q.business} /></span></div></td>
                <td className="py-2 pr-3 whitespace-nowrap">{fmtInt(q.impressions)} Impr. · {fmtInt(q.clicks)} Klicks<div className="text-xs text-slate-500">Pos. {fmtNum(q.position)} · CTR {fmtPct(q.ctr)}</div></td>
                <td className="py-2">{q.editorial_action}
                  {q.review_terms.length > 0 && <div className="mt-1 text-xs text-slate-500">Überschriften-Wortabgleich: {q.review_terms.join(", ")}</div>}
                </td>
              </tr>)}</tbody>
            </table>
          </div>
        </Card>)}
        <p className="text-xs text-slate-500">{d.method}</p>
      </>}
    </div>
  );
}
