import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { backlinkCategories } from "../components/BacklinkEditor";
import { Badge, Button, Card, ErrorBox, Field, Input, Modal, Notice, Select, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth, type Site } from "../lib/context";
import { fmtDateTime } from "../lib/format";

const TOKEN_STATUS = { active: "Aktiv", expired: "Abgelaufen", invalidated: "Ungültig" };
type Token = { id: number; name: string; site_id: number; expires_at: string; status: keyof typeof TOKEN_STATUS; allow_action_requests?: boolean };
type NewToken = Token & { token: string };
const ACTION_LABEL = {
  crawl: "Crawl starten", cro_check: "CRO-Seitencheck starten", report_snapshot: "Berichtssnapshot erstellen",
  backlink_save: "Backlink speichern", backlink_verify: "Backlinks prüfen",
  measure_create: "Maßnahme anlegen", measure_status: "Maßnahmenstatus ändern", measure_delete: "Maßnahme löschen",
};
type BacklinkProposal = {
  source_url: string; target_url: string | null; anchor: string | null;
  assessment: {
    category: string | null; acquisition: string | null; relevance: string | null; editorial: boolean | null;
    domain_rating: number | null; rating_provider: string | null;
  };
};
type ActionRequest = {
  id: number; action: keyof typeof ACTION_LABEL; site_name: string; site_url: string; token_name: string; expires_at: string;
  backlink?: BacklinkProposal; backlink_id?: number | null;
  cro_urls?: string[]; cro_source?: string;
  measure?: Record<string, unknown>; measure_current?: Record<string, unknown>; work_item_id?: number; status?: string;
};

function BacklinkProposalDetails({ proposal, backlinkId }: { proposal: BacklinkProposal; backlinkId?: number | null }) {
  const assessment = proposal.assessment;
  const fields = [
    ["Quelle", proposal.source_url], ["Ziel", proposal.target_url], ["Anker", proposal.anchor],
    ["Kategorie", assessment.category && backlinkCategories[assessment.category]],
    ["Entstehung", assessment.acquisition && ({ organic: "Organisch", self_published: "Selbst veröffentlicht",
      paid: "Bezahlt", partner: "Partnerschaft" } as Record<string, string>)[assessment.acquisition]],
    ["Relevanz", assessment.relevance && ({ low: "Niedrig", medium: "Mittel", high: "Hoch" } as Record<string, string>)[assessment.relevance]],
    ["Quellenreferenz", assessment.editorial == null ? null : assessment.editorial ? "Ja" : "Nein"],
    ["Domain Rating", assessment.domain_rating], ["Anbieter", assessment.rating_provider],
  ];
  return <div className="mt-2 text-sm">
    <p>{backlinkId ? `Backlink #${backlinkId} aktualisieren` : "Neuen Backlink anlegen"}</p>
    <dl className="grid gap-x-3 gap-y-1 break-all sm:grid-cols-[auto_1fr]">
      {fields.map(([label, value]) => <div key={label} className="contents"><dt>{label}</dt><dd>{value ?? "–"}</dd></div>)}
    </dl>
  </div>;
}

export default function McpSettings() {
  const { user } = useAuth();
  const client = useQueryClient();
  const tokenKey = ["mcp-tokens", user?.id];
  const projects = useQuery({ queryKey: ["sites"], queryFn: () => api.get<Site[]>("/sites") });
  const tokens = useQuery({ queryKey: tokenKey, queryFn: () => api.get<Token[]>("/mcp/tokens") });
  const approvalKey = ["mcp-action-requests", user?.id];
  const approvals = useQuery({ queryKey: approvalKey, queryFn: () => api.get<ActionRequest[]>("/mcp/action-requests"), refetchInterval: 10000 });
  const [name, setName] = useState("");
  const [siteId, setSiteId] = useState("");
  const [days, setDays] = useState("30");
  const [allowActions, setAllowActions] = useState(false);
  const [issued, setIssued] = useState<NewToken | null>(null);
  const [copied, setCopied] = useState("");
  const refresh = () => client.invalidateQueries({ queryKey: tokenKey });
  const create = useMutation({
    mutationFn: () => api.post<NewToken>("/mcp/tokens", { name: name.trim(), site_id: Number(siteId), expires_in_days: Number(days),
      ...(allowActions ? { allow_action_requests: true } : {}) }),
    gcTime: 0,
    onSuccess: (result) => {
      setIssued(result);
      setName("");
      setCopied("");
      void refresh();
    },
  });
  const revoke = useMutation({
    mutationFn: (id: number) => api.del(`/mcp/tokens/${id}`),
    onSuccess: async () => { await refresh(); await client.invalidateQueries({ queryKey: approvalKey }); },
  });
  const decide = useMutation({
    mutationFn: ({ id, decision }: { id: number; decision: "approve" | "reject" }) => api.post(`/mcp/action-requests/${id}/${decision}`),
    onSettled: async () => {
      await client.invalidateQueries({ queryKey: approvalKey });
      await client.invalidateQueries({ queryKey: ["sites"] });
      await client.invalidateQueries({ queryKey: ["backlinks"] });
    },
  });
  const origin = window.location.origin;
  const secure = window.location.protocol === "https:" || ["localhost", "127.0.0.1", "[::1]"].includes(window.location.hostname);
  const config = issued && JSON.stringify({
    mcpServers: {
      "seo-werkbank": {
        command: "python",
        args: ["-m", "app.mcp_server"],
        env: { SEO_MCP_API_URL: origin, SEO_MCP_API_TOKEN: issued.token },
      },
    },
  }, null, 2);
  const close = () => { setIssued(null); setCopied(""); create.reset(); };
  const copy = async (value: string) => {
    try { await navigator.clipboard.writeText(value); setCopied("Kopiert."); }
    catch { setCopied("Markiere den Wert im Feld, um ihn zu kopieren."); }
  };
  return <Card title="MCP" description="Vergib lesenden Zugriff auf ein Projekt für deinen MCP-Client.">
    {projects.isLoading || tokens.isLoading ? <Spinner label="MCP-Einstellungen laden…" /> : null}
    {(projects.error || tokens.error) && <ErrorBox error={projects.error ?? tokens.error} />}
    {!secure && <Notice tone="warn">Verwende für die Client-Verbindung die HTTPS-Adresse deiner Installation.</Notice>}
    <form className="space-y-3" onSubmit={(event) => { event.preventDefault(); create.mutate(); }}>
      <div className="grid gap-3 md:grid-cols-3">
        <Field label="Name"><Input required maxLength={80} value={name} onChange={(event) => setName(event.target.value)} placeholder="z. B. Desktop-Client" /></Field>
        <Field label="Projekt"><Select required value={siteId} onChange={(event) => setSiteId(event.target.value)}>
          <option value="">Projekt auswählen</option>
          {projects.data?.map((site) => <option key={site.id} value={site.id}>{site.name}</option>)}
        </Select></Field>
        <Field label="Gültigkeit"><Select value={days} onChange={(event) => setDays(event.target.value)}>
          <option value="7">7 Tage</option><option value="30">30 Tage</option><option value="90">90 Tage</option>
        </Select></Field>
      </div>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={allowActions}
        onChange={(event) => setAllowActions(event.target.checked)} /> Aktionsanfragen für Crawls, CRO-Seitenchecks, Berichtssnapshots, Backlinks und Maßnahmen erlauben</label>
      <Button type="submit" variant="primary" loading={create.isPending} disabled={!name.trim() || !siteId}>Token erstellen</Button>
      {create.error && <ErrorBox error={create.error} />}
    </form>
    {!!tokens.data?.length && <ul className="mt-4 divide-y divide-slate-200 dark:divide-slate-700">
      {tokens.data.map((token) => <li key={token.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
        <div>
          <div className="font-medium">{token.name}</div>
          <div className="text-sm text-slate-500">
            {projects.data?.find((site) => site.id === token.site_id)?.name ?? `Projekt ${token.site_id}`} · {fmtDateTime(token.expires_at)}
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Badge>{TOKEN_STATUS[token.status]}</Badge>
          {token.allow_action_requests && <Badge>Anfragen erlaubt</Badge>}
          <Button size="sm" loading={revoke.isPending && revoke.variables === token.id}
            onClick={() => { if (window.confirm(`Token „${token.name}“ widerrufen?`)) revoke.mutate(token.id); }}>Widerrufen</Button>
        </div>
      </li>)}
    </ul>}
    {revoke.error && <ErrorBox error={revoke.error} />}
    <section className="mt-4 space-y-2" aria-label="MCP-Freigaben">
      <h3 className="font-medium">MCP-Freigaben</h3>
      {approvals.error && <ErrorBox error={approvals.error} />}
      {approvals.data?.length === 0 && <p className="text-sm text-slate-500">Keine offenen Anfragen.</p>}
      {approvals.data?.map((row) => <div key={row.id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-200 p-3 dark:border-slate-700">
        <div className="min-w-0"><p className="font-medium">{ACTION_LABEL[row.action]} · {row.site_name}</p>
          <p className="text-sm text-slate-500">{row.site_url} · {row.token_name} · bis {fmtDateTime(row.expires_at)}</p>
          {row.action === "cro_check" && <div className="mt-2 text-sm"><p>Besuchsdatenquelle: {row.cro_source ?? "auto"}</p>
            <ul className="list-inside list-disc break-all">{row.cro_urls?.map((url) => <li key={url}>{url}</li>)}</ul></div>}
          {row.backlink && <BacklinkProposalDetails proposal={row.backlink} backlinkId={row.backlink_id} />}
          {(row.measure || row.measure_current) && <div className="mt-2 text-sm">
            {row.work_item_id && <p>Maßnahme #{row.work_item_id}{row.status && ` · Neuer Status: ${row.status}`}</p>}
            <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-all">{JSON.stringify(row.measure ?? row.measure_current, null, 2)}</pre>
          </div>}
          {row.action === "backlink_verify" && <p className="mt-1 text-sm">Prüft bis zu 300 erfasste Quellen per HTTP.</p>}
        </div>
        <div className="flex gap-2">
          <Button size="sm" disabled={decide.isPending} onClick={() => decide.mutate({ id: row.id, decision: "reject" })}>Ablehnen</Button>
          <Button size="sm" variant="primary" disabled={decide.isPending}
            onClick={() => decide.mutate({ id: row.id, decision: "approve" })}>Bestätigen</Button>
        </div>
      </div>)}
      {decide.error && <ErrorBox error={decide.error} />}
      {decide.isSuccess && decide.data?.status === "approved" && <Notice tone="info">
        {decide.data.cro_run_id ? "Der CRO-Seitencheck wurde gestartet."
          : decide.data.crawl_id ? "Der Crawl wurde gestartet."
          : decide.data.verification_job_id ? "Die Backlink-Prüfung wurde gestartet."
          : decide.data.backlink_id ? "Der Backlink wurde gespeichert."
          : decide.data.work_item_id ? "Die Maßnahme wurde bearbeitet." : "Der Berichtssnapshot wurde erstellt."}
      </Notice>}
    </section>
    {issued && <Modal open onClose={close} title="MCP-Token erstellt" wide footer={<Button onClick={close}>Fertig</Button>}>
      <div className="space-y-3">
        <Notice tone="warn">Der vollständige Token ist nur jetzt sichtbar. Speichere ihn im Secret-Speicher deines Clients.</Notice>
        <Field label="MCP-Token"><Input readOnly value={issued.token} onFocus={(event) => event.target.select()} /></Field>
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => void copy(issued.token)}>Token kopieren</Button>
          {secure && config && <Button onClick={() => void copy(config)}>Client-Konfiguration kopieren</Button>}
        </div>
        {secure && <p className="text-sm text-slate-500">Die Konfiguration verwendet den auf dem Client installierten SEO-Werkbank-MCP-Adapter (stdio).</p>}
        <p role="status" className="text-sm">{copied}</p>
      </div>
    </Modal>}
  </Card>;
}
