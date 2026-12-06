import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../lib/api";
import { fmtDate } from "../lib/format";
import { Badge, Button, ErrorBox, Field, Modal, Select, Url } from "./ui";

export const backlinkCategories: Record<string, string> = {
  editorial: "Redaktioneller Artikel",
  self_published: "Selbst veröffentlichter Fachartikel",
  press_release: "Pressemitteilung",
  directory: "Branchenverzeichnis",
  partner: "Hersteller- oder Partnerlink",
  comment: "Blogkommentar",
  social: "Social Media",
  owned: "Eigene Domain",
  unlinked_mention: "Unverlinkte Markennennung",
  spam: "Spam / minderwertig",
};

const acquisitionLabels: Record<string, string> = {
  organic: "Organisch",
  self_published: "Selbst veröffentlicht",
  paid: "Bezahlt",
  partner: "Partnerschaft",
};
const relevanceLabels: Record<string, string> = { low: "Niedrig", medium: "Mittel", high: "Hoch" };
const placementLabels: Record<string, string> = {
  references: "Quellenverzeichnis", body: "Hauptinhalt", nav: "Navigation", footer: "Fußzeile",
  aside: "Seitenleiste", header: "Kopfzeile", unknown: "Unbekannt", comment: "Kommentarbereich",
};

type Occurrence = { url: string; anchor: string; rel: string[]; placement: string; section: string; position: number };
type Assessment = {
  category?: string; acquisition?: string; relevance?: string; editorial?: boolean;
  domain_rating?: number; rating_provider?: string;
};
type Profile = { score: number | null; coverage: number };
export type BacklinkRow = {
  id: number; source_url: string; target_url: string | null; anchor: string | null; origin: string; status: string;
  assessment: Assessment | null;
  profiles?: { technical: Profile; editorial: Profile };
  evidence: {
    final_url: string; title: string; links: Occurrence[]; brand_term: string; unlinked_brand: boolean | null;
    brand_linked: boolean | null; noindex_detected: boolean; canonical: string | null; link_limit_reached: boolean;
    relevance?: { value: string; model: string } | null; suggested_category?: string;
  } | null;
};

function ProfileRating({ profile }: { profile?: Profile }) {
  if (!profile) return null;
  return <p className="text-xs text-slate-500 dark:text-slate-400">
    {profile.score == null ? "Zu wenig Daten für eine Einordnung" : `Interne Einordnung ${profile.score}/100`}
    {" · "}{profile.coverage} % der Kriteriengewichte verfügbar
  </p>;
}

function Choice({ value, options, onChange }: { value: string; options: Record<string, string>; onChange: (value: string) => void }) {
  return <Select value={value} onChange={(event) => onChange(event.target.value)}>
    <option value="">Unbekannt</option>
    {Object.entries(options).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
  </Select>;
}

function BacklinkEvidence({ row, path }: { row: BacklinkRow; path: string }) {
  const history = useQuery<{ items: { checked_at: string; previous_status: string; current_status: string; current_occurrences: number }[] }>({
    queryKey: ["backlink-history", path, row.id],
    queryFn: () => api.get(`${path}/${row.id}/history`),
  });
  const evidence = row.evidence;
  const assessment = row.assessment;
  const relevance = assessment?.relevance
    ? `${relevanceLabels[assessment.relevance]} · manuell`
    : evidence?.relevance ? `${relevanceLabels[evidence.relevance.value]} · Ollama (${evidence.relevance.model})` : "Unbekannt";
  return <div className="space-y-3 border-t border-slate-200 pt-4 text-sm dark:border-slate-700">
    {evidence && <>
      <p>Geprüfte Seite <Url href={evidence.final_url} label={evidence.title || evidence.final_url} /></p>
      {row.status === "source_error" && <p>Die letzte Prüfung ist fehlgeschlagen. Hier steht der letzte auswertbare Befund.</p>}
      {evidence.link_limit_reached && <p>Das Limit für Links auf der Quellseite wurde erreicht.</p>}
      {evidence.suggested_category && <p>Regelbasierter Vorschlag · {backlinkCategories[evidence.suggested_category]}</p>}
    </>}
    <div className="grid gap-3 sm:grid-cols-2">
      <section>
        <h3 className="font-semibold">Technisches Linkprofil</h3>
        <ProfileRating profile={row.profiles?.technical} />
        <ul className="mt-1 space-y-1">
          <li>Linkvorkommen · {evidence ? evidence.links.length : "Ungeprüft"}</li>
          <li>Indexierungshinweis · {evidence ? evidence.noindex_detected ? "Noindex erkannt" : "Kein Noindex erkannt" : "Unbekannt"}</li>
          {evidence?.canonical && <li>Canonical · <Url href={evidence.canonical} label="URL öffnen" /></li>}
          <li>Domain Rating · {assessment?.domain_rating != null ? `${assessment.domain_rating} (${assessment.rating_provider})` : "Nicht erfasst"}</li>
          <li>Themenrelevanz · {relevance}</li>
        </ul>
      </section>
      <section>
        <h3 className="font-semibold">Redaktionelles Quellenprofil</h3>
        <ProfileRating profile={row.profiles?.editorial} />
        <ul className="mt-1 space-y-1">
          <li>Quellenreferenz · {assessment?.editorial == null ? "Offen" : assessment.editorial ? "Manuell bestätigt" : "Manuell verneint"}</li>
          <li>Link im Quellenabschnitt · {evidence?.links.some((link) => link.placement === "references") ? "Regelbasiert erkannt" : "Offen"}</li>
          <li>Marke „{evidence?.brand_term || "Projektname"}“ · {evidence?.unlinked_brand ? "Unverlinkt gefunden" : evidence?.brand_linked ? "Im Linktext gefunden" : "Offen"}</li>
          <li>Entstehung · {assessment?.acquisition ? `${acquisitionLabels[assessment.acquisition]} · manuell` : "Offen"}</li>
          <li>Themenrelevanz · {relevance}</li>
        </ul>
      </section>
    </div>
    <p className="text-xs text-slate-500 dark:text-slate-400">Die Punkte dienen der internen Einordnung. Die Kriteriengewichte sind in der Dokumentation der Backlink-Analyse beschrieben.</p>
    {!!evidence?.links.length && <ul className="max-h-52 space-y-2 overflow-auto">
      {evidence.links.map((link) => <li key={link.position} className="rounded border border-slate-200 p-2 dark:border-slate-700">
        <Url href={link.url} label={link.anchor || link.url} />{" · "}
        {placementLabels[link.placement]}{link.section && ` · ${link.section}`}{" "}
        {(link.rel.length ? link.rel : ["ohne rel"]).map((token) => <Badge key={token}>{token}</Badge>)}
      </li>)}
    </ul>}
    {history.error && <ErrorBox error={history.error} onRetry={() => history.refetch()} />}
    {!!history.data?.items.length && <section>
      <h3 className="font-semibold">Prüfverlauf</h3>
      <ul className="mt-1 space-y-1">
        {history.data.items.map((item, index) => <li key={index}>
          {fmtDate(item.checked_at)} · {item.previous_status} → {item.current_status}
          {item.current_occurrences != null && ` · ${item.current_occurrences} Fundstellen`}
        </li>)}
      </ul>
    </section>}
  </div>;
}

export default function BacklinkEditor({ siteId, row, onClose, onSaved }: {
  siteId: number; row: BacklinkRow | null; onClose: () => void; onSaved: () => void;
}) {
  const [source, setSource] = useState(row?.source_url ?? "");
  const [target, setTarget] = useState(row?.target_url ?? "");
  const [anchor, setAnchor] = useState(row?.anchor ?? "");
  const [assessment, setAssessment] = useState<Assessment>(row?.assessment ?? {});
  const change = (values: Partial<Assessment>) => setAssessment((current) => ({ ...current, ...values }));
  const mention = assessment.category === "unlinked_mention";
  const path = `/sites/${siteId}/backlinks`;
  const save = useMutation({
    mutationFn: () => {
      const body = {
        source_url: source.trim(), target_url: mention ? null : target.trim() || null,
        anchor: mention ? null : anchor.trim() || null, assessment,
      };
      return row ? api.put(`${path}/${row.id}`, body) : api.post(path, body);
    },
    onSuccess: onSaved,
  });
  const close = () => { if (!save.isPending) onClose(); };
  return <Modal open onClose={close} title={row ? "Backlink bearbeiten" : "Backlink eintragen"} wide>
    <form className="space-y-4" onSubmit={(event) => { event.preventDefault(); if (!save.isPending) save.mutate(); }}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Quell-URL"><input autoFocus type="url" required maxLength={2048} value={source} onChange={(event) => setSource(event.target.value)} placeholder="https://beispiel.de/artikel" /></Field>
        <Field label="Kategorie"><Choice value={assessment.category ?? ""} options={backlinkCategories} onChange={(category) => change({ category: category || undefined })} /></Field>
        {!mention && <>
          <Field label="Ziel-URL (optional)"><input type="text" maxLength={2048} value={target} onChange={(event) => setTarget(event.target.value)} /></Field>
          <Field label="Ankertext (optional)"><input maxLength={500} value={anchor} onChange={(event) => setAnchor(event.target.value)} /></Field>
        </>}
        <Field label="Entstehung"><Choice value={assessment.acquisition ?? ""} options={acquisitionLabels} onChange={(acquisition) => change({ acquisition: acquisition || undefined })} /></Field>
        <Field label="Thematische Relevanz"><Choice value={assessment.relevance ?? ""} options={relevanceLabels} onChange={(relevance) => change({ relevance: relevance || undefined })} /></Field>
        <Field label="Redaktionelle Quellenreferenz"><Choice value={assessment.editorial == null ? "" : String(assessment.editorial)}
          options={{ true: "Ja", false: "Nein" }} onChange={(value) => change({ editorial: value ? value === "true" : undefined })} /></Field>
        <Field label="Externes Domain Rating (optional)"><input type="number" min={0} max={100} step="any"
          value={assessment.domain_rating ?? ""} onChange={(event) => change({ domain_rating: event.target.value ? event.target.valueAsNumber : undefined })} /></Field>
        {assessment.domain_rating != null && <Field label="Anbieter des Ratings"><input required maxLength={80}
          value={assessment.rating_provider ?? ""} onChange={(event) => change({ rating_provider: event.target.value })} /></Field>}
      </div>
      {row && <BacklinkEvidence row={row} path={path} />}
      {save.error && <ErrorBox error={save.error} />}
      <div className="flex justify-end gap-2">
        <Button type="button" onClick={close}>Abbrechen</Button>
        <Button type="submit" variant="primary" loading={save.isPending}>Speichern</Button>
      </div>
    </form>
  </Modal>;
}
