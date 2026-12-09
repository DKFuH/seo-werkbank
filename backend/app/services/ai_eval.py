"""Reproducible comparison of AI generation settings and model profiles on real audit findings.

Runs the same prompts against several configurations and records what can be measured without a human
judge: duration, truncation, answer length and how many figures in the answer are not in the data.
Quality still needs a human read; the report keeps the answers for that.
"""
from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field

from ..integrations import ai
from .ai_evidence import grounding_report


@dataclass(frozen=True)
class EvalCase:
    label: str
    task: str
    prompt: str


@dataclass(frozen=True)
class EvalConfig:
    label: str
    use_profile: bool = False  # apply the stored task profile (model, technical budget) first
    model: str | None = None
    temperature: str | None = None
    max_output_tokens: str | None = None

    @classmethod
    def parse(cls, spec: str) -> EvalConfig:
        """``label:temperature=0.15,max_output_tokens=500,model=llama3.1:8b`` (all keys optional)."""
        label, _, rest = spec.partition(":")
        values: dict[str, str] = {}
        for part in filter(None, (p.strip() for p in rest.split(","))):
            key, sep, value = part.partition("=")
            if not sep or key not in {"temperature", "max_output_tokens", "model", "profile"}:
                raise ValueError(f"Unbekannte Angabe in Konfiguration '{spec}': {part}")
            values[key] = value.strip()
        use_profile = values.pop("profile", "false").lower() in {"1", "true", "yes", "ja"}
        if not label.strip():
            raise ValueError("Jede Konfiguration braucht einen Namen vor dem Doppelpunkt")
        return cls(label=label.strip(), use_profile=use_profile, **values)

    def apply(self, base: dict, task: str) -> tuple[dict, str]:
        cfg, profile = ai.task_configuration(base, task) if self.use_profile else (dict(base), "eval")
        for key in ("model", "temperature", "max_output_tokens"):
            if (value := getattr(self, key)) is not None:
                cfg[key] = value
        ai.GenerationOptions.model_validate(cfg)
        return cfg, profile


@dataclass
class EvalResult:
    case: str
    task: str
    config: str
    profile: str
    model: str | None
    temperature: str | None
    max_output_tokens: str | None
    seconds: float | None = None
    truncated: bool | None = None
    chars: int = 0
    checked_numbers: int = 0
    unverified_numbers: list[str] = field(default_factory=list)
    error: str | None = None
    output: str = ""


Complete = Callable[[dict, str], Awaitable[ai.Completion]]


async def run_eval(base_cfg: dict, cases: list[EvalCase], configs: list[EvalConfig],
                   complete: Complete | None = None, clock: Callable[[], float] = time.perf_counter) -> list[EvalResult]:
    """Run every case with every configuration, sequentially (local models do not like parallel load)."""
    if base_cfg.get("provider", "none") == "none":
        raise ValueError("Kein KI-Anbieter eingerichtet; die Evaluation ruft keinen Ersatzanbieter auf.")
    run = complete or ai.complete_with_metadata
    results: list[EvalResult] = []
    for case in cases:
        data_part = case.prompt.split("DATA (JSON):", 1)[-1]
        for config in configs:
            cfg, profile = config.apply(base_cfg, case.task)
            result = EvalResult(case.label, case.task, config.label, profile, cfg.get("model"),
                                str(cfg.get("temperature")) if cfg.get("temperature") is not None else None,
                                str(cfg.get("max_output_tokens")) if cfg.get("max_output_tokens") is not None else None)
            started = clock()
            try:
                completion = await run(cfg, case.prompt)
            except ai.AIError as exc:
                result.error = str(exc)
            else:
                report = grounding_report(completion.text, data_part)
                result.truncated = completion.truncated
                result.chars = len(completion.text)
                result.checked_numbers = report["checked_numbers"]
                result.unverified_numbers = report["unverified_numbers"]
                result.output = completion.text
            result.seconds = round(clock() - started, 2)
            results.append(result)
    return results


def summary(results: list[EvalResult]) -> list[dict]:
    """Per configuration: runs, errors, truncations, mean seconds and unverified figures."""
    groups: dict[str, list[EvalResult]] = {}
    for r in results:
        groups.setdefault(r.config, []).append(r)
    rows = []
    for config, items in groups.items():
        ok = [r for r in items if not r.error]
        rows.append({
            "config": config, "runs": len(items), "errors": len(items) - len(ok),
            "truncated": sum(1 for r in ok if r.truncated),
            "mean_seconds": round(sum(r.seconds or 0 for r in ok) / len(ok), 2) if ok else None,
            "mean_chars": round(sum(r.chars for r in ok) / len(ok)) if ok else None,
            "unverified_numbers": sum(len(r.unverified_numbers) for r in ok),
        })
    return rows


def to_json(results: list[EvalResult]) -> dict:
    return {"summary": summary(results), "results": [asdict(r) for r in results]}


def to_markdown(results: list[EvalResult]) -> str:
    lines = [
        "# KI-Profilvergleich", "",
        "Gemessen: Dauer, Abschneiden am Tokenlimit, Antwortlänge und Zahlen ohne Beleg im Kontext. "
        "Die fachliche Qualität muss beim Lesen der Antworten bewertet werden.", "",
        "| Konfiguration | Läufe | Fehler | Abgeschnitten | Ø Sekunden | Ø Zeichen | Zahlen ohne Beleg |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summary(results):
        lines.append(f"| {row['config']} | {row['runs']} | {row['errors']} | {row['truncated']} | "
                     f"{row['mean_seconds'] if row['mean_seconds'] is not None else '–'} | "
                     f"{row['mean_chars'] if row['mean_chars'] is not None else '–'} | {row['unverified_numbers']} |")
    for r in results:
        lines += ["", f"## {r.case} · {r.config}",
                  f"Profil `{r.profile}`, Modell `{r.model}`, Temperatur {r.temperature}, max. Token {r.max_output_tokens}, "
                  f"{r.seconds} s{', abgeschnitten' if r.truncated else ''}"]
        if r.error:
            lines.append(f"Fehler: {r.error}")
            continue
        if r.unverified_numbers:
            lines.append("Zahlen ohne Beleg: " + ", ".join(r.unverified_numbers))
        lines += ["", r.output]
    return "\n".join(lines) + "\n"
