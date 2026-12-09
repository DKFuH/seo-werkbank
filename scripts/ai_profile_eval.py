"""Compare AI generation settings or model profiles on real audit findings of your own installation.

Runs explain_issue / prioritise_fixes for several findings of one crawl with every configuration given
and writes a JSON and a Markdown report. Uses the AI provider configured in the app's settings; it never
switches to another provider. Run sequentially on purpose: local models slow down under parallel load.

Examples (from the repository root, with the backend environment active):

  python scripts/ai_profile_eval.py --crawl-id 12 \
      --config "standard:temperature=0.3,max_output_tokens=600" \
      --config "technisch:temperature=0.15,max_output_tokens=500" \
      --config "technisch-400:temperature=0.15,max_output_tokens=400"

  python scripts/ai_profile_eval.py --crawl-id 12 --profiles --config "llama8b:model=llama3.1:8b"

Reports are written to ./ai-eval-<timestamp>.json/.md unless --out is given.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.api.integrations import AITaskIn, _prepare_ai_run
from app.audit.rules import RULES
from app.db import session_scope
from app.models import Crawl, Issue, Site, User
from app.services.ai_eval import EvalCase, EvalConfig, run_eval, to_json, to_markdown
from app.services.settings_store import get_setting
from sqlalchemy import func, select


def build_cases(crawl_id: int, rule_ids: list[str], tasks: list[str], findings: int) -> tuple[list[EvalCase], dict]:
    with session_scope() as db:
        crawl = db.get(Crawl, crawl_id)
        if crawl is None:
            raise SystemExit(f"Crawl {crawl_id} nicht gefunden")
        owner = db.get(User, db.get(Site, crawl.site_id).owner_id)
        if not rule_ids:
            rows = db.execute(select(Issue.rule_id, func.count()).where(Issue.crawl_id == crawl_id)
                              .group_by(Issue.rule_id).order_by(func.count().desc())).all()
            rule_ids = [rule for rule, _ in rows if rule in RULES][:findings]
        if not rule_ids:
            raise SystemExit("Der Crawl hat keine Befunde, die sich auswerten lassen")
        cases = []
        for task in tasks:
            targets = rule_ids if task == "explain_issue" else [None]
            for rule in targets:
                body = AITaskIn(task=task, crawl_id=crawl_id, rule_id=rule)
                prompt, _meta, _site, _data = _prepare_ai_run(body, owner, db)
                cases.append(EvalCase(label=f"{task}:{rule}" if rule else task, task=task, prompt=prompt))
        return cases, get_setting(db, "ai")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--crawl-id", type=int, required=True)
    parser.add_argument("--rules", default="", help="Kommagetrennte Regel-IDs; Standard: häufigste Befunde")
    parser.add_argument("--findings", type=int, default=3, help="Anzahl Befunde ohne --rules (Standard 3)")
    parser.add_argument("--tasks", default="explain_issue,prioritise_fixes")
    parser.add_argument("--config", action="append", default=[], help="name:key=value,... (temperature, max_output_tokens, model, profile)")
    parser.add_argument("--profiles", action="store_true", help="Zusätzlich die gespeicherten Aufgabenprofile als eigene Konfiguration")
    parser.add_argument("--out", default="", help="Dateipfad ohne Endung")
    args = parser.parse_args()

    configs = [EvalConfig.parse(spec) for spec in args.config]
    if args.profiles:
        configs.insert(0, EvalConfig(label="gespeicherte Profile", use_profile=True))
    if not configs:
        parser.error("Mindestens eine --config oder --profiles angeben")
    tasks = [t.strip() for t in args.tasks.split(",") if t.strip()]
    cases, cfg = build_cases(args.crawl_id, [r.strip() for r in args.rules.split(",") if r.strip()], tasks, args.findings)
    try:
        results = asyncio.run(run_eval(cfg, cases, configs))
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    out = Path(args.out or f"ai-eval-{datetime.now():%Y%m%d-%H%M%S}")
    out.with_suffix(".json").write_text(json.dumps(to_json(results), ensure_ascii=False, indent=2), encoding="utf-8")
    out.with_suffix(".md").write_text(to_markdown(results), encoding="utf-8")
    print(f"{len(results)} Läufe. Bericht: {out.with_suffix('.md')}")


if __name__ == "__main__":
    main()
