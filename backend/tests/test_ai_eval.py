import json

import httpx
import pytest

from app.integrations import ai
from app.services import ai_eval
from app.services.ai_evidence import cited_sources, extract_numbers, unverified_numbers
from app.services.settings_store import DEFAULTS


def test_technical_defaults_apply_only_to_technical_tasks():
    cfg = {**DEFAULTS["ai"], "provider": "ollama"}
    technical, profile = ai.task_configuration(cfg, "explain_issue")
    content, other = ai.task_configuration(cfg, "content_brief")
    _, _, request = ai._chat_request(technical, "prompt", "system", stream=False)
    assert profile == "technical"
    assert request["options"] == {"temperature": 0.15, "num_predict": 500, "num_ctx": 8192}
    assert other == "default" and content["temperature"] == "0.3" and content["max_output_tokens"] == "600"
    # An administrator can still clear the technical budget to inherit the base values.
    inherited, _ = ai.task_configuration({**cfg, "technical_temperature": "", "technical_max_output_tokens": ""}, "explain_issue")
    assert inherited["temperature"] == "0.3" and inherited["max_output_tokens"] == "600"


def test_openai_payload_uses_technical_budget():
    cfg = {**DEFAULTS["ai"], "provider": "openai_compatible", "base_url": "https://compatible.example/v1"}
    technical, _ = ai.task_configuration(cfg, "prioritise_fixes")
    _, _, request = ai._chat_request(technical, "prompt", "system", stream=False)
    assert request["max_tokens"] == 500 and request["temperature"] == 0.15


@pytest.mark.parametrize(("answer", "data", "expected"), [
    ("Es gibt 1.234 Klicks und 45 % CTR.", {"clicks": 1234, "ctr": 0.45}, []),
    ("Es gibt 1,234 clicks.", {"clicks": 1234}, []),
    ("Score 87,6 von 100.", {"score": 87.64, "max": 100}, []),
    ("Es sind 999 Seiten betroffen.", {"affected": 12}, ["999"]),
    ("Schritt 1, Schritt 2 und 3 Punkte.", {}, []),
    ("Stand 2026-11-30 laut [S2], siehe https://example.com/seite-2024.", {}, []),
])
def test_unverified_numbers_tolerate_notation_and_ignore_dates(answer, data, expected):
    assert unverified_numbers(answer, data) == expected


def test_numbers_in_context_strings_count_as_evidence():
    data = json.dumps({"examples": [{"details": "Title hat 72 Zeichen"}]})
    assert unverified_numbers("Der Title ist 72 Zeichen lang.", data) == []
    assert extract_numbers("am 01.12.2026 waren es 152 URLs") == ["152"]


def test_cited_sources_split_known_and_unknown():
    assert cited_sources("Laut [S1] und [S9], erneut [S1].", ["S1", "S2"]) == {"cited": ["S1"], "unknown": ["S9"]}


def test_eval_config_parsing_and_validation():
    config = ai_eval.EvalConfig.parse("technisch:temperature=0.15,max_output_tokens=500,model=llama3.1:8b")
    assert (config.label, config.temperature, config.max_output_tokens, config.model) == ("technisch", "0.15", "500", "llama3.1:8b")
    assert ai_eval.EvalConfig.parse("profil:profile=true").use_profile
    with pytest.raises(ValueError):
        ai_eval.EvalConfig.parse("x:api_key=secret")
    with pytest.raises(ValueError):
        ai_eval.EvalConfig.parse(":temperature=0.1")


@pytest.mark.asyncio
async def test_eval_runs_every_case_and_config_against_the_configured_provider(monkeypatch):
    seen = []

    def handle(request):
        body = json.loads(request.content)
        seen.append(body)
        text = "Betroffen sind 12 URLs." if body["options"]["num_predict"] == 500 else "Betroffen sind 400 URLs."
        return httpx.Response(200, json={"message": {"content": text}, "done_reason": "stop"})

    original = httpx.AsyncClient
    monkeypatch.setattr(ai.httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs))
    base = {**DEFAULTS["ai"], "provider": "ollama", "model": "base", "model_technical": "tech:8b"}
    cases = [ai_eval.EvalCase("a", "explain_issue", 'TASK: x\n\nDATA (JSON):\n{"affected_url_count": 12}'),
             ai_eval.EvalCase("b", "explain_issue", 'TASK: x\n\nDATA (JSON):\n{"affected_url_count": 12}')]
    configs = [ai_eval.EvalConfig("profil", use_profile=True), ai_eval.EvalConfig("lang", max_output_tokens="900")]
    ticks = iter(range(100))
    results = await ai_eval.run_eval(base, cases, configs, clock=lambda: float(next(ticks)))
    assert len(results) == 4 and len(seen) == 4
    assert {(r.config, r.model, r.profile) for r in results} == {("profil", "tech:8b", "technical"), ("lang", "base", "eval")}
    profil = [r for r in results if r.config == "profil"]
    lang = [r for r in results if r.config == "lang"]
    assert all(not r.unverified_numbers for r in profil)
    assert all(r.unverified_numbers == ["400"] for r in lang)
    summary = {row["config"]: row for row in ai_eval.summary(results)}
    assert summary["lang"]["unverified_numbers"] == 2 and summary["profil"]["mean_seconds"] == 1.0
    markdown = ai_eval.to_markdown(results)
    assert "| profil | 2 | 0 | 0 |" in markdown and "Zahlen ohne Beleg: 400" in markdown
    assert ai_eval.to_json(results)["results"][0]["output"]


@pytest.mark.asyncio
async def test_eval_refuses_to_run_without_provider_and_records_errors():
    with pytest.raises(ValueError):
        await ai_eval.run_eval({"provider": "none"}, [], [ai_eval.EvalConfig("x")])

    async def failing(cfg, prompt):
        raise ai.AIError("Der KI-Anbieter antwortete mit HTTP 500")

    results = await ai_eval.run_eval({"provider": "ollama", "model": "m"}, [ai_eval.EvalCase("a", "explain_issue", "p")],
                                     [ai_eval.EvalConfig("x")], complete=failing)
    assert results[0].error and ai_eval.summary(results)[0]["errors"] == 1


def test_eval_script_builds_prompts_from_a_real_crawl(crawled):
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "scripts" / "ai_profile_eval.py"
    spec = importlib.util.spec_from_file_location("ai_profile_eval", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cases, cfg = module.build_cases(crawled["crawl_id"], [], ["explain_issue", "prioritise_fixes"], 2)
    assert [c.task for c in cases].count("explain_issue") == 2 and cases[-1].task == "prioritise_fixes"
    assert all("DATA (JSON):" in c.prompt for c in cases)
    assert cfg["technical_max_output_tokens"] == "500"
