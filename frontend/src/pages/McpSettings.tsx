import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Button, Card, ErrorBox, Field, Input, Modal, Notice, Select, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth, type Site } from "../lib/context";
import { fmtDateTime } from "../lib/format";

const TOKEN_STATUS = { active: "Aktiv", expired: "Abgelaufen", invalidated: "Ungültig" };
type Token = { id: number; name: string; site_id: number; expires_at: string; status: keyof typeof TOKEN_STATUS };
type NewToken = Token & { token: string };

export default function McpSettings() {
  const { user } = useAuth();
  const client = useQueryClient();
  const tokenKey = ["mcp-tokens", user?.id];
  const projects = useQuery({ queryKey: ["sites"], queryFn: () => api.get<Site[]>("/sites") });
  const tokens = useQuery({ queryKey: tokenKey, queryFn: () => api.get<Token[]>("/mcp/tokens") });
  const [name, setName] = useState("");
  const [siteId, setSiteId] = useState("");
  const [days, setDays] = useState("30");
  const [issued, setIssued] = useState<NewToken | null>(null);
  const [copied, setCopied] = useState("");
  const refresh = () => client.invalidateQueries({ queryKey: tokenKey });
  const create = useMutation({
    mutationFn: () => api.post<NewToken>("/mcp/tokens", { name: name.trim(), site_id: Number(siteId), expires_in_days: Number(days) }),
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
    onSuccess: refresh,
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
          <Button size="sm" loading={revoke.isPending && revoke.variables === token.id}
            onClick={() => { if (window.confirm(`Token „${token.name}“ widerrufen?`)) revoke.mutate(token.id); }}>Widerrufen</Button>
        </div>
      </li>)}
    </ul>}
    {revoke.error && <ErrorBox error={revoke.error} />}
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
