import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import {
  Activity, Bell, FileSearch, FileText, Gauge, Globe2, Languages, LayoutDashboard, Link2, LogOut, MapPin, Menu, Moon, Network,
  PenLine, Search, Settings, Share2, ListTree, Sun, Swords, Braces, Bug, KeyRound, LineChart, X, Sigma, Bot, BarChart3,
  Layers, ChevronRight, ClipboardList, Eye, FilePen, History, Microscope, Radar, RefreshCw, ShieldCheck, Target, TrendingUp, BadgeEuro,
  MapPinned, MessageSquareQuote, HeartPulse, Sparkles, Lightbulb, CircleHelp, Send, PanelLeftClose, PanelLeftOpen, ListChecks,
} from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth, useSite, useTheme } from "../lib/context";

export interface NavGroup {
  section: string;
  /** One line under the section name, so a group says what question it answers. */
  hint?: string;
  /** Always-open groups have no toggle. */
  fixed?: boolean;
  items: { to: string; label: string; icon: ReactNode }[];
}

const i = (Icon: typeof Bug) => <Icon className="h-4 w-4" />;

/**
 * Grouped by the question a user brings, not by when a feature was built:
 * Analyse (is the site technically sound?), Sichtbarkeit (where are we found?), Content (what do we write?),
 * Conversion (does it pay off?), Maßnahmen (what do we do next?).
 */
export const NAV: NavGroup[] = [
  { section: "Übersicht", fixed: true, items: [
    { to: "/", label: "Übersicht", icon: i(LayoutDashboard) },
    { to: "/priorities", label: "Prioritäten-Center", icon: i(ListChecks) },
    { to: "/sites", label: "Websites", icon: i(Globe2) },
    { to: "/project-assistant", label: "SEO-Assistent", icon: i(Bot) },
    { to: "/ai-results", label: "KI-Ergebnisse", icon: i(History) },
  ] },
  { section: "Analyse", hint: "Technischer Zustand", items: [
    { to: "/audit", label: "Website-Audit", icon: i(Bug) },
    { to: "/crawler", label: "Crawler", icon: i(FileSearch) },
    { to: "/redirects", label: "Weiterleitungen", icon: i(RefreshCw) },
    { to: "/diagnostics", label: "Tracking & Rendering", icon: i(Activity) },
    { to: "/internal-links", label: "Interne Verlinkung", icon: i(Network) },
    { to: "/sitemaps", label: "Sitemaps & Indexierung", icon: i(ListTree) },
    { to: "/schema", label: "Strukturierte Daten", icon: i(Braces) },
    { to: "/pagespeed", label: "PageSpeed", icon: i(Gauge) },
    { to: "/international", label: "Internationales SEO", icon: i(Languages) },
    { to: "/local", label: "Lokales SEO", icon: i(MapPin) },
  ] },
  { section: "Sichtbarkeit", hint: "Google, Bing, KI-Antworten, Wettbewerb", items: [
    { to: "/search-console", label: "Search Console", icon: i(LineChart) },
    { to: "/search-performance", label: "Suchmaschinen-Performance", icon: i(BarChart3) },
    { to: "/bing", label: "Bing & IndexNow", icon: i(Send) },
    { to: "/logs", label: "Logfile & 404", icon: i(FileText) },
    { to: "/rank-tracking", label: "Ranktracker", icon: i(TrendingUp) },
    { to: "/keywords", label: "Keyword-Recherche", icon: i(KeyRound) },
    { to: "/serp", label: "SERP-Analyse", icon: i(Search) },
    { to: "/ai-visibility", label: "KI-Erwähnungen", icon: i(Eye) },
    { to: "/ai-intelligence", label: "KI-Empfehlungen & Referrals", icon: i(Sparkles) },
    { to: "/geo", label: "GEO-Check", icon: i(Bot) },
    { to: "/research-monitoring", label: "SEO-Verlauf & GEO", icon: i(History) },
    { to: "/competitors", label: "Wettbewerber", icon: i(Swords) },
    { to: "/competitor-radar", label: "Themenradar", icon: i(Radar) },
    { to: "/backlinks", label: "Backlinks", icon: i(Link2) },
  ] },
  { section: "Content", hint: "Recherche, Texte, Qualität", items: [
    { to: "/research", label: "SEO-Research", icon: i(Microscope) },
    { to: "/content", label: "Content-Optimierung", icon: i(PenLine) },
    { to: "/wdf-idf", label: "WDF*IDF", icon: i(Sigma) },
    { to: "/content-refresh", label: "Content-Refresh", icon: i(RefreshCw) },
    { to: "/url-portfolio", label: "URL-Portfolio", icon: i(Target) },
    { to: "/content-gap", label: "Content-Gaps", icon: i(Layers) },
    { to: "/content-intelligence", label: "Content Intelligence", icon: i(TrendingUp) },
    { to: "/content-proposals", label: "Content-Entwürfe", icon: i(FilePen) },
    { to: "/content-studio", label: "Content Studio", icon: i(Lightbulb) },
    { to: "/research-quality", label: "Qualität & CRO", icon: i(MessageSquareQuote) },
  ] },
  { section: "Conversion", hint: "Besucher, Vertrauen, Wert", items: [
    { to: "/matomo", label: "Matomo", icon: i(BarChart3) },
    { to: "/external-analytics", label: "GA4, Clarity & lokale SERPs", icon: i(Globe2) },
    { to: "/conversion-trust", label: "Conversion & Trust", icon: i(ShieldCheck) },
    { to: "/opportunity-value", label: "Wirtschaftliche Chancen", icon: i(BadgeEuro) },
  ] },
  { section: "Maßnahmen", hint: "Aufgaben und Nachweise", items: [
    { to: "/seo-work", label: "SEO-Maßnahmen", icon: i(ClipboardList) },
    { to: "/seo-evidence", label: "Lokale Nachweise", icon: i(MapPinned) },
    { to: "/health", label: "Website Health", icon: i(HeartPulse) },
    { to: "/monitoring", label: "Monitoring", icon: i(Activity) },
    { to: "/reports", label: "Berichte", icon: i(FileText) },
  ] },
  { section: "System", fixed: true, items: [
    { to: "/settings", label: "Einstellungen", icon: i(Settings) },
    { to: "/maintenance", label: "System & Wartung", icon: i(Activity) },
    { to: "/help", label: "Hilfe & Handbuch", icon: i(CircleHelp) },
  ] },
];

/** Section that holds the current route; a nested route such as /audit/issues/x belongs to /audit. */
export function sectionFor(pathname: string): string | undefined {
  let best: { section: string; len: number } | undefined;
  for (const g of NAV) {
    for (const item of g.items) {
      const hit = item.to === "/" ? pathname === "/" : pathname === item.to || pathname.startsWith(item.to + "/");
      if (hit && (!best || item.to.length > best.len)) best = { section: g.section, len: item.to.length };
    }
  }
  return best?.section;
}

const NAV_KEY = "seo-werkbank:nav-open";

function readOpen(): string[] {
  try {
    const v = JSON.parse(localStorage.getItem(NAV_KEY) ?? "[]");
    return Array.isArray(v) ? v.filter((x) => typeof x === "string") : [];
  } catch {
    return [];
  }
}

function NavGroupBlock({ group, active, open, onToggle }: { group: NavGroup; active: boolean; open: boolean; onToggle: () => void }) {
  const expanded = group.fixed || open || active;
  const id = "nav-" + group.section.toLowerCase().replace(/[^a-z0-9]+/g, "-");
  return (
    <div className={group.section === "System" ? "mt-auto" : undefined}>
      {group.fixed ? (
        <div className="mb-1 px-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">{group.section}</div>
      ) : (
        <button type="button" onClick={onToggle} aria-expanded={expanded} aria-controls={id} disabled={active}
          title={active ? "Enthält die geöffnete Seite" : undefined}
          className={clsx("group flex w-full items-center gap-1.5 rounded-lg px-2 py-1 text-left transition",
            !active && "hover:bg-slate-100 dark:hover:bg-slate-800")}>
          <ChevronRight className={clsx("h-3.5 w-3.5 shrink-0 text-slate-400 transition-transform", expanded && "rotate-90")} />
          <span className="min-w-0 flex-1">
            <span className={clsx("block text-[11px] font-semibold uppercase tracking-wider",
              active ? "text-brand-700 dark:text-brand-300" : "text-slate-500 dark:text-slate-400")}>{group.section}</span>
            {group.hint && !expanded && <span className="block truncate text-xs text-slate-600 dark:text-slate-400">{group.hint}</span>}
          </span>
          {!expanded && <span className="text-[11px] tabular-nums text-slate-400 dark:text-slate-500">{group.items.length}</span>}
        </button>
      )}
      {expanded && (
        <ul id={id} className={clsx("space-y-0.5", !group.fixed && "mt-0.5")}>
          {group.items.map((item) => (
            <li key={item.to}>
              <NavLink to={item.to} end={item.to === "/"}
                className={({ isActive }) => clsx("flex items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm transition",
                  isActive ? "bg-brand-50 font-medium text-brand-700 dark:bg-brand-900/30 dark:text-brand-200"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-slate-50")}>
                {item.icon}{item.label}
              </NavLink>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Brand() {
  return (
    <Link to="/" className="flex shrink-0 items-center gap-3 rounded-lg" aria-label="SEO-Werkbank – Übersicht">
      <Share2 className="hidden h-7 w-7 sm:block" aria-hidden="true" />
      <span className="leading-tight">
        <span className="block text-sm font-bold sm:text-xl">SEO-Werkbank</span>
        <span className="hidden text-xs text-blue-100 sm:block">Open-Source SEO-Suite</span>
      </span>
    </Link>
  );
}

export default function Layout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const { sites, site, setSiteId } = useSite();
  const [dark, toggleTheme] = useTheme();
  const [open, setOpen] = useState(false);
  const [sidebarVisible, setSidebarVisible] = useState(true);
  const location = useLocation();
  useEffect(() => setOpen(false), [location.pathname]);
  useEffect(() => {
    if (!open) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [open]);
  const { data: alerts } = useQuery({ queryKey: ["alerts", "unread"], queryFn: () => api.get("/alerts", { unread: true, per_page: 1 }), refetchInterval: 60_000 });
  const unread = alerts?.unread ?? 0;
  const activeSection = sectionFor(location.pathname);
  const [openGroups, setOpenGroups] = useState<string[]>(readOpen);
  const toggleGroup = (section: string) => setOpenGroups((prev) => {
    const next = prev.includes(section) ? prev.filter((s) => s !== section) : [...prev, section];
    try { localStorage.setItem(NAV_KEY, JSON.stringify(next)); } catch { /* storage unavailable: keep in memory only */ }
    return next;
  });
  const visibleNav = NAV.map((group) => ({
    ...group,
    items: group.items.filter((item) => item.to !== "/maintenance" || user?.is_admin),
  })).filter((group) => group.items.length > 0);

  const sidebar = (
    <nav className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-3 pb-5 pt-1.5" aria-label="Hauptnavigation">
      {visibleNav.map((group) => (
        <NavGroupBlock key={group.section} group={group} active={group.section === activeSection}
          open={openGroups.includes(group.section)} onToggle={() => toggleGroup(group.section)} />
      ))}
    </nav>
  );

  return (
    <div className="workspace-shell min-h-screen text-slate-900 dark:text-slate-100">
      <header className="workspace-header sticky top-0 z-30 flex h-16 items-center gap-2 px-2.5 text-white sm:gap-4 sm:px-6">
        <button type="button" className="workspace-icon lg:hidden" onClick={() => setOpen(true)} aria-label="Menü öffnen" aria-expanded={open}><Menu className="h-5 w-5" /></button>
        {!sidebarVisible && <button type="button" className="workspace-icon hidden lg:inline-flex" onClick={() => setSidebarVisible(true)} aria-label="Navigation einblenden"><PanelLeftOpen className="h-5 w-5" /></button>}
        <Brand />
        {sites.length > 0 ? (
          <div className="relative min-w-0 max-w-64 flex-1 sm:ml-10">
            <Globe2 className="pointer-events-none absolute left-3 top-1/2 hidden h-5 w-5 -translate-y-1/2 sm:block" />
            <select aria-label="Ausgewählte Website" value={site?.id ?? ""} onChange={(e) => setSiteId(Number(e.target.value))}
              className="h-10 w-full truncate rounded-xl border border-white/40 bg-white/10 pl-2 pr-1 text-sm font-semibold text-white hover:bg-white/20 sm:pl-10">
              {sites.map((s) => <option className="bg-white text-slate-900 dark:bg-slate-800 dark:text-white" key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </div>
        ) : <Link to="/sites" className="min-w-0 truncate rounded text-sm hover:underline">Website anlegen</Link>}
        {site?.active_crawl && <span className="hidden text-sm text-blue-100 xl:inline">Crawl läuft</span>}
        <div className="ml-auto flex shrink-0 items-center gap-0.5 sm:gap-1">
          <Link to="/monitoring?tab=alerts" className="workspace-icon relative" aria-label={`Meldungen (${unread} ungelesen)`}>
            <Bell className="h-5 w-5" />
            {unread > 0 && <span className="absolute right-0 top-0 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-700 px-1 text-[10px] font-semibold">{unread > 99 ? "99+" : unread}</span>}
          </Link>
          <Link to="/help" className="workspace-icon hidden sm:inline-flex" aria-label="Hilfe & Handbuch"><CircleHelp className="h-5 w-5" /></Link>
          <details className="relative"
            onBlur={(event) => {
              if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false;
            }}
            onKeyDown={(event) => {
              if (event.key !== "Escape" || !event.currentTarget.open) return;
              event.currentTarget.open = false;
              event.currentTarget.querySelector("summary")?.focus();
            }}>
            <summary aria-label="Kontomenü" className="workspace-avatar flex h-9 w-9 cursor-pointer list-none items-center justify-center rounded-full bg-blue-50 text-sm font-bold text-brand-800 hover:bg-white">
              {user?.email.charAt(0).toUpperCase() || "?"}
            </summary>
            <div className="absolute right-0 top-full mt-2 w-56 rounded-2xl border border-slate-200 bg-white p-2 text-sm text-slate-800 shadow-lg dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100">
              <p className="break-all px-3 py-2 font-semibold">{user?.email}</p>
              <button type="button" onClick={toggleTheme} className="workspace-menu-item">
                {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}{dark ? "Helles Design" : "Dunkles Design"}
              </button>
              <button type="button" onClick={logout} className="workspace-menu-item"><LogOut className="h-4 w-4" />Abmelden</button>
            </div>
          </details>
        </div>
      </header>
      {open && (
        <div className="fixed inset-x-0 bottom-0 top-16 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/50" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 flex w-64 max-w-[85vw] flex-col bg-white shadow-xl dark:bg-slate-900">
            <button type="button" autoFocus className="workspace-menu-item m-2 w-auto justify-end" onClick={() => setOpen(false)} aria-label="Menü schließen"><X className="h-5 w-5" /></button>
            {sidebar}
          </aside>
        </div>
      )}
      <div className="mx-auto flex max-w-[1800px] gap-3 p-2 sm:p-3 lg:py-4">
        {sidebarVisible && <aside className="sticky top-20 hidden h-[calc(100dvh-5rem)] w-56 shrink-0 flex-col lg:flex xl:w-60">
          <button type="button" onClick={() => setSidebarVisible(false)} className="workspace-menu-item mb-1 w-auto self-end" aria-label="Navigation einklappen"><PanelLeftClose className="h-5 w-5" /></button>
          {sidebar}
        </aside>}
        <main className="workspace-main min-h-[calc(100dvh-6rem)] min-w-0 flex-1 rounded-[20px] bg-white p-4 sm:p-6 xl:p-8 dark:bg-slate-900">{children}</main>
      </div>
    </div>
  );
}
