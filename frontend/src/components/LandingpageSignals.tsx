import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Card, EmptyState, ErrorBox, Spinner } from "./ui";

type Cro = { items: { url: string; title: string | null; h1_present: boolean;
  meta_description_present: boolean; text_contains_possible_cta: boolean;
  manual_reviews: { criterion: string; result: string }[] }[]; method: string };

/** Existing crawl text signals and manually recorded CRO observations. */
export default function LandingpageSignals({ siteId }: { siteId: number }) {
  const query = useQuery<Cro>({ queryKey: ["quality-cro", siteId],
    queryFn: () => api.get(`/sites/${siteId}/research/cro-audit`) });
  return <Card title="Landingpage-Signale (Crawler)" description="Textsignale und manuell erfasste Beobachtungen aus SEO-Research.">
    <p className="mb-3 text-xs text-slate-500">Worttreffer sind keine visuelle UX-Prüfung oder Conversion-Messung. Der Browser-Seitencheck oben untersucht zusätzlich den ersten Bildschirm, die Handyansicht und Formulare.</p>
    {query.isLoading && <Spinner />}
    {query.error && <ErrorBox error={query.error} onRetry={() => query.refetch()} />}
    {query.data?.items.length === 0 && <EmptyState title="Keine gecrawlten HTML-Seiten" />}
    {query.data?.items.slice(0, 50).map((page) => <div key={page.url} className="mb-3 border-b border-slate-100 pb-2 text-sm dark:border-slate-800">
      <strong className="break-all">{page.title ?? page.url}</strong>
      <p className="text-xs">H1: {page.h1_present ? "vorhanden" : "fehlt"} · Meta: {page.meta_description_present ? "vorhanden" : "fehlt"}
        {" · "}CTA-Wort im Text: {page.text_contains_possible_cta ? "gefunden" : "nicht gefunden"}</p>
      {page.manual_reviews.map((review, i) => <p className="text-xs text-slate-500" key={i}>{review.criterion}: {review.result}</p>)}
    </div>)}
    <p className="text-xs text-slate-500">{query.data?.method}</p>
  </Card>;
}
