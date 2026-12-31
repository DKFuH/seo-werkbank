"""Which search-data features exist per provider. The single source for the API, MCP and docs/BING_PARITY_PLAN.md.

Status values:
- implemented: a code path exists and is covered by tests against recorded or mocked responses
- unverified_live: implemented, but not yet confirmed with authorized live provider data
- missing: the provider offers the data, but this project does not use it yet
- unsupported: the provider API does not offer it (or not in the adapter's documented contract)
"""
from __future__ import annotations

STATUSES = ("implemented", "unverified_live", "missing", "unsupported")
PROVIDERS = ("google", "bing")

# (key, label, {provider: (status, reason)})
CAPABILITIES: list[tuple[str, str, dict[str, tuple[str, str]]]] = [
    ("performance", "Performance (Klicks, Impressionen)", {
        "google": ("implemented", "Tägliche Search-Analytics-Daten, API-Sync und CSV-Import."),
        "bing": ("unverified_live", "Tageswerte aus GetRankAndTrafficStats, als normalisierte Historie gespeichert."),
    }),
    ("history", "Geplanter historischer Import", {
        "google": ("implemented", "Monitor „gsc“ synchronisiert regelmäßig."),
        "bing": ("unverified_live", "Monitor „bing“ speichert Snapshots und importiert sie idempotent."),
    }),
    ("device_country", "Geräte und Länder", {
        "google": ("implemented", "Datasets device und country."),
        "bing": ("unsupported", "Nicht Teil der dokumentierten Bing-Webmaster-JSON-Operationen."),
    }),
    ("query_page", "Query-/URL-Zuordnung", {
        "google": ("implemented", "Dataset query_page."),
        "bing": ("unverified_live", "Begrenzte Query-zu-Seite- und Seite-zu-Query-Abfragen."),
    }),
    ("opportunities", "Chancen und Top 3", {
        "google": ("implemented", "Keyword-Portfolio aus gespeicherten GSC-Daten."),
        "bing": ("missing", "Bing-Historie ist noch nicht an das Keyword-Portfolio angebunden."),
    }),
    ("rank_tracking", "Ranktracking (Beobachtungen)", {
        "google": ("implemented", "Manuelle und importierte Beobachtungen."),
        "bing": ("implemented", "Manuelle und importierte Beobachtungen mit engine=bing."),
    }),
    ("content_gap", "Content-Gap", {
        "google": ("implemented", "Aus gespeicherten GSC-Daten."),
        "bing": ("missing", "Hängt noch fest an gsc_rows."),
    }),
    ("decay", "Content-Decay", {
        "google": ("implemented", "Content Intelligence über GSC-Zeiträume."),
        "bing": ("unverified_live", "Nur begrenzte Stichprobe in der Bing-Inhaltsanalyse."),
    }),
    ("cannibalization", "Kannibalisierung", {
        "google": ("implemented", "Content Intelligence über Query-/URL-Paare."),
        "bing": ("unverified_live", "Nur begrenzte Stichprobe in der Bing-Inhaltsanalyse."),
    }),
    ("topic_radar", "Themenradar", {
        "google": ("missing", "Themenradar nutzt Crawl-Daten, keine Anbieterdaten."),
        "bing": ("missing", "Themenradar nutzt Crawl-Daten, keine Anbieterdaten."),
    }),
    ("index_status", "Indexstatus", {
        "google": ("implemented", "URL-Inspection-Batches mit Verlauf."),
        "bing": ("unverified_live", "GetUrlInfo als Einzelabfrage, ohne gespeicherten Verlauf."),
    }),
    ("sitemaps", "Sitemaps", {
        "google": ("implemented", "Sitemap-Verlauf in Index Intelligence."),
        "bing": ("unverified_live", "Feed-Liste als Einzelabfrage."),
    }),
    ("crawl_stats", "Crawl-Statistik", {
        "google": ("unsupported", "Die Search Console API bietet keine Crawl-Statistik."),
        "bing": ("unverified_live", "GetCrawlStats im Überblick."),
    }),
    ("backlinks", "Backlinks", {
        "google": ("unsupported", "Die Search Console API bietet den Links-Bericht nicht an."),
        "bing": ("unverified_live", "Linkanzahl und verlinkende URLs, Vollständigkeit unbestätigt."),
    }),
    ("monitoring", "Monitoring und Alerts", {
        "google": ("implemented", "Positionsänderungen gespeicherter Keywords."),
        "bing": ("implemented", "Sync-Fehler und Kontingentgrenzen als Alert; keine Positionsalerts."),
    }),
    ("combined", "Gemeinsame Ansicht (Summe)", {
        "google": ("implemented", "Klicks und Impressionen über gemeinsam abgedeckte Tage, keine Position."),
        "bing": ("implemented", "Klicks und Impressionen über gemeinsam abgedeckte Tage, keine Position."),
    }),
]


def matrix() -> list[dict]:
    return [{"key": key, "label": label,
             **{p: {"status": status, "reason": reason} for p, (status, reason) in providers.items()}}
            for key, label, providers in CAPABILITIES]


DOC_START = "<!-- capabilities:start -->"
DOC_END = "<!-- capabilities:end -->"


def markdown() -> str:
    lines = ["| Funktion | Google Search Console | Bing Webmaster |", "|---|---|---|"]
    for _key, label, providers in CAPABILITIES:
        cells = [f"`{providers[p][0]}`: {providers[p][1]}" for p in PROVIDERS]
        lines.append(f"| {label} | {cells[0]} | {cells[1]} |")
    return "\n".join(lines)
