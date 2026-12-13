import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, errorMessage } from "../lib/api";
import { Badge, Button, Card, Field, Textarea } from "./ui";

export type BusinessSignal = {
  intent: "transactional" | "commercial" | "informational" | "brand";
  intent_signals: string[]; local: boolean; local_signals: string[];
  priority: boolean; priority_signals: string[]; weight: number;
};
type Profile = { local_terms: string[]; brand_terms: string[]; priority_terms: string[] };
type ProfileKey = keyof Profile;

const INTENT: Record<BusinessSignal["intent"], { label: string; tone: string } | null> = {
  transactional: { label: "Kaufabsicht", tone: "green" },
  commercial: { label: "Vergleich", tone: "blue" },
  brand: { label: "Marke", tone: "gray" },
  informational: null,
};

/** Small badges that show why a query was weighted, with the matched words as tooltip. */
export function BusinessBadges({ business }: { business?: BusinessSignal }) {
  if (!business) return null;
  const intent = INTENT[business.intent];
  return <span className="inline-flex flex-wrap gap-1">
    {intent && <Badge tone={intent.tone} title={business.intent_signals.join(", ")}>{intent.label}</Badge>}
    {business.local && <Badge tone="amber" title={business.local_signals.join(", ")}>Ortsbezug</Badge>}
    {business.priority && <Badge tone="purple" title={business.priority_signals.join(", ")}>Geschäftsbegriff</Badge>}
    {business.weight !== 1 && <span className="text-xs text-slate-500">×{business.weight.toLocaleString("de-DE")}</span>}
  </span>;
}

const FIELDS: { key: ProfileKey; label: string; hint: string; placeholder: string }[] = [
  { key: "local_terms", label: "Orte und Region", hint: "Ortsbezug ×1,5", placeholder: "Sohren\nHunsrück\nKirchberg" },
  { key: "priority_terms", label: "Eigene Geschäftsbegriffe", hint: "×1,5 – Leistungen, die Anfragen bringen", placeholder: "Küchenstudio\nEinbauküche\nTischlerei" },
  { key: "brand_terms", label: "Marke", hint: "nur gekennzeichnet, nicht höher gewichtet", placeholder: "Klas Küchen" },
];
const split = (text: string) => text.split(/[\n,;]/).map(s => s.trim()).filter(Boolean);

/** Per-project terms for the business weighting in Content-Refresh and Content-Gap. */
export function BusinessProfileCard({ siteId }: { siteId: number }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<Record<ProfileKey, string>>({ local_terms: "", brand_terms: "", priority_terms: "" });
  const [message, setMessage] = useState("");
  const profile = useQuery<Profile>({
    queryKey: ["business-profile", siteId],
    queryFn: () => api.get(`/sites/${siteId}/business-profile`),
  });
  useEffect(() => {
    if (profile.data) setDraft({
      local_terms: profile.data.local_terms.join("\n"), brand_terms: profile.data.brand_terms.join("\n"),
      priority_terms: profile.data.priority_terms.join("\n"),
    });
  }, [profile.data]);
  const save = useMutation({
    mutationFn: () => api.put<Profile>(`/sites/${siteId}/business-profile`, {
      local_terms: split(draft.local_terms), brand_terms: split(draft.brand_terms), priority_terms: split(draft.priority_terms),
    }),
    onSuccess: (data) => {
      qc.setQueryData(["business-profile", siteId], data);
      void qc.invalidateQueries({ queryKey: ["content-refresh", siteId] });
      void qc.invalidateQueries({ queryKey: ["content-gap", siteId] });
      setMessage("Gespeichert. Die Listen werden neu gewichtet.");
    },
    onError: (e) => setMessage(errorMessage(e)),
  });
  const count = profile.data ? profile.data.local_terms.length + profile.data.priority_terms.length + profile.data.brand_terms.length : 0;

  return <Card title="Gewichtung nach Geschäftswert"
    description={count ? `${count} Projektbegriffe hinterlegt` : "Noch keine Orte oder Geschäftsbegriffe hinterlegt – nur allgemeine Signalwörter aktiv."}
    actions={<Button size="sm" onClick={() => setOpen(o => !o)} aria-expanded={open}>{open ? "Schließen" : "Begriffe bearbeiten"}</Button>}>
    <p className="text-sm text-slate-600 dark:text-slate-300">Kaufnahe Suchanfragen (z. B. „Preis“, „kaufen“, „Beratung“) zählen ×2, Vergleiche ×1,5, höchstens ×4.
      Die Gewichtung ändert nur die Reihenfolge, nie die gemessenen GSC-Werte, und ist eine Annahme, kein Umsatzwert.</p>
    {open && <form className="mt-3 space-y-3" onSubmit={(e) => { e.preventDefault(); setMessage(""); save.mutate(); }}>
      <div className="grid gap-3 md:grid-cols-3">
        {FIELDS.map(f => <Field key={f.key} label={f.label} hint={f.hint}>
          <Textarea rows={4} value={draft[f.key]} placeholder={f.placeholder}
            onChange={(e) => setDraft(d => ({ ...d, [f.key]: e.target.value }))} />
        </Field>)}
      </div>
      <p className="text-xs text-slate-500">Ein Begriff pro Zeile, höchstens 30 je Feld. Einzelwörter treffen auch Wortanfänge („Küche“ → „Küchenstudio“), nie Wortteile in der Mitte.</p>
      <div className="flex items-center gap-3">
        <Button type="submit" variant="primary" loading={save.isPending}>Speichern</Button>
        {message && <span role="status" className="text-sm">{message}</span>}
      </div>
    </form>}
  </Card>;
}
