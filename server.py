#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Local leaderboard API + static server for Synapse.

Run with:
    .venv/bin/python server.py

Routes:
    GET /api/rankings/<source>[?refresh=1]
    GET /api/rankings                    -> source metadata
    GET /...                             -> static files
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import re
import threading
import zlib
import time
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlparse
from urllib.request import Request, urlopen

from lxml import html
import openpyxl

BASE_DIR = Path(__file__).resolve().parent
CACHE_DIR = BASE_DIR / ".cache" / "rankings"
FALLBACK_DIR = BASE_DIR / "fallback"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
FALLBACK_DIR.mkdir(parents=True, exist_ok=True)
CACHE_TTL_SECONDS = 30 * 60

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

SOURCES = {
    "aa": {
        "title": "Artificial Analysis",
        "url": "https://artificialanalysis.ai/leaderboards/models",
        "scoreLabel": "Intelligence",
        "digits": 0,
    },
    "oc": {
        "title": "OpenCompass",
        "url": "https://rank.opencompass.org.cn/leaderboard-llm",
        "scoreLabel": "均分",
        "digits": 2,
    },
    "hf": {
        "title": "Hugging Face",
        "url": "https://huggingface.co/spaces/open-llm-leaderboard/open_llm_leaderboard",
        "scoreLabel": "Average",
        "digits": 2,
    },
    "lmsys": {
        "title": "LMSYS Arena",
        "url": "https://lmarena.ai/leaderboard",
        "scoreLabel": "Elo",
        "digits": 1,
    },
    "livebench": {
        "title": "LiveBench",
        "url": "https://livebench.ai/",
        "scoreLabel": "Overall",
        "digits": 1,
    },
    "superclue": {
        "title": "SuperCLUE",
        "url": "https://www.superclueai.com/generalpage",
        "scoreLabel": "总分",
        "digits": 2,
    },
}

# Captured data endpoints. Overrides are stored locally so a user can point a
# built-in source at a mirror or a compatible captured endpoint.
DEFAULT_ENDPOINTS = {
    "aa": "https://artificialanalysis.ai/leaderboards/models",
    "oc": "",
    "hf": "https://hf-mirror.com/datasets/open-llm-leaderboard/contents/resolve/main/data/train-00000-of-00001.parquet",
    "lmsys": "https://hf-mirror.com/datasets/lmarena-ai/leaderboard-dataset/resolve/main/text/latest-00000-of-00001.parquet",
    "livebench": "",
    "superclue": "",
}
ENDPOINT_CONFIG_PATH = CACHE_DIR / "source-endpoints.json"
_ENDPOINT_LOCK = threading.Lock()


def _load_endpoint_config() -> dict:
    try:
        data = json.loads(ENDPOINT_CONFIG_PATH.read_text("utf-8"))
        if isinstance(data, dict):
            data.setdefault("overrides", {})
            data.setdefault("last", {})
            return data
    except Exception:
        pass
    return {"overrides": {}, "last": {}}


def _save_endpoint_config(config: dict) -> None:
    ENDPOINT_CONFIG_PATH.write_text(
        json.dumps(config, ensure_ascii=False, indent=2), "utf-8"
    )


def _endpoint_override(key: str) -> str:
    with _ENDPOINT_LOCK:
        value = _load_endpoint_config().get("overrides", {}).get(key, "")
        return value.strip() if isinstance(value, str) else ""


def _record_endpoint(key: str, endpoint: str) -> None:
    endpoint = (endpoint or "").strip()
    if not endpoint:
        return
    with _ENDPOINT_LOCK:
        config = _load_endpoint_config()
        config.setdefault("last", {})[key] = endpoint
        _save_endpoint_config(config)


def _source_config_payload() -> dict:
    config = _load_endpoint_config()
    overrides = config.get("overrides", {})
    last = config.get("last", {})
    sources = {}
    for key, meta in SOURCES.items():
        cached = _read_cache(key) or _read_fallback(key) or {}
        endpoint = (
            (overrides.get(key) or "").strip()
            or (last.get(key) or "").strip()
            or (cached.get("endpoint") or "").strip()
            or DEFAULT_ENDPOINTS.get(key, "")
        )
        sources[key] = {
            "title": meta["title"],
            "endpoint": endpoint,
            "override": (overrides.get(key) or "").strip(),
            "defaultEndpoint": DEFAULT_ENDPOINTS.get(key, ""),
        }
    return {"sources": sources}


# Normalize organizations coming from different leaderboards into a small set
# of logo keys used by the front end.
VENDOR_ALIASES = {
    "anthropic": "anthropic",
    "openai": "openai",
    "google": "gemini",
    "google deepmind": "gemini",
    "deepmind": "gemini",
    "gemini": "gemini",
    "meta": "meta",
    "facebook": "meta",
    "meta-llama": "meta",
    "xai": "xai",
    "x-ai": "xai",
    "spacexai": "xai",
    "spacex ai": "xai",
    "alibaba": "qwen",
    "qwen": "qwen",
    "aliyun": "qwen",
    "阿里巴巴": "qwen",
    "阿里": "qwen",
    "通义千问": "qwen",
    "deepseek": "deepseek",
    "deepseek-ai": "deepseek",
    "深度求索": "deepseek",
    "moonshot": "moonshot",
    "moonshot ai": "moonshot",
    "moonshotai": "moonshot",
    "kimi": "moonshot",
    "月之暗面": "moonshot",
    "minimax": "minimax",
    "mistral": "mistral",
    "mistral ai": "mistral",
    "mistralai": "mistral",
    "z.ai": "zhipu",
    "zai": "zhipu",
    "z ai": "zhipu",
    "zhipu": "zhipu",
    "zhipu ai": "zhipu",
    "智谱": "zhipu",
    "智谱ai": "zhipu",
    "智谱 ai": "zhipu",
    "baidu": "baidu",
    "百度": "baidu",
    "bytedance": "doubao",
    "字节跳动": "doubao",
    "doubao": "doubao",
    "豆包": "doubao",
    "01.ai": "yi",
    "01-ai": "yi",
    "01ai": "yi",
    "yi": "yi",
    "零一万物": "yi",
    "microsoft": "microsoft",
    "nvidia": "nvidia",
    "cohere": "cohere",
    "tencent": "tencent",
    "腾讯": "tencent",
    "stepfun": "stepfun",
    "stepfun ai": "stepfun",
    "阶跃星辰": "stepfun",
    "ai2": "ai2",
    "allen institute for ai": "ai2",
    "ibm": "ibm",
    "ai21": "ai21",
    "ai21 labs": "ai21",
    "reka": "reka",
    "reka ai": "reka",
    "liquid": "liquid",
    "liquid ai": "liquid",
    "upstage": "upstage",
    "perplexity": "perplexity",
    "amazon": "amazon",
    "aws": "amazon",
    "inclusionai": "inclusionai",
    "institute of foundation models": "ifm",
    "ifm": "ifm",
    "openbmb": "openbmb",
    "nous research": "nousresearch",
    "nousresearch": "nousresearch",
    "thinking machines": "thinkingmachines",
    "thinkingmachines": "thinkingmachines",
    "lg ai research": "lg",
    "lgai": "lg",
    "reflection": "reflection",
    "xiaomi": "xiaomi",
    "小米": "xiaomi",
    "小米集团": "xiaomi",
    "swiss ai initiative": "swissai",
    "nanbeige": "nanbeige",
    "longcat": "longcat",
    "motif technologies": "motif",
    "motif": "motif",
    "sarvam": "sarvam",
    "kwaikat": "kwaikat",
    "inception-ai": "inception",
    "inceptionai": "inception",
    "inception": "inception",
    "ant-group": "antgroup",
    "antgroup": "antgroup",
    "ant group": "antgroup",
    "meituan": "meituan",
    "美团": "meituan",
    "iflytek": "iflytek",
    "科大讯飞": "iflytek",
    "abacus.ai": "abacus",
    "abacus": "abacus",
    "稀宇科技": "minimax",
    "allenai": "ai2",
    "tii uae": "tii",
    "tii": "tii",
    "arcee ai": "arcee",
    "arcee": "arcee",
    "deep cogito": "deepcogito",
    "deepcogito": "deepcogito",
    "thinky": "thinkingmachines",
    "huggingface": "huggingface",
    "hugging face": "huggingface",
    "zephyr": "huggingface",
    "smollm": "huggingface",
    "internlm": "internlm",
    "snowflake": "snowflake",
    "stability": "stability",
    "stability ai": "stability",
    "stablelm": "stability",
    "openchat": "openchat",
    "dbrx": "dbrx",
}

ORG_DISPLAY = {
    "google": "Google",
    "google deepmind": "Google DeepMind",
    "deepmind": "Google DeepMind",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "meta": "Meta",
    "meta-llama": "Meta",
    "x-ai": "xAI",
    "xai": "xAI",
    "spacexai": "xAI",
    "alibaba": "Alibaba",
    "qwen": "Alibaba",
    "deepseek": "DeepSeek",
    "deepseek-ai": "DeepSeek",
    "moonshot": "Moonshot AI",
    "moonshot ai": "Moonshot AI",
    "moonshotai": "Moonshot AI",
    "minimax": "MiniMax",
    "mistral": "Mistral AI",
    "mistral ai": "Mistral AI",
    "mistralai": "Mistral AI",
    "z.ai": "Z.ai",
    "zai": "Z.ai",
    "z ai": "Z.ai",
    "zhipu": "Z.ai",
    "智谱ai": "智谱 AI",
    "智谱 ai": "智谱 AI",
    "baidu": "Baidu",
    "百度": "百度",
    "bytedance": "字节跳动",
    "字节跳动": "字节跳动",
    "doubao": "字节跳动",
    "01-ai": "01.AI",
    "01.ai": "01.AI",
    "microsoft": "Microsoft",
    "nvidia": "NVIDIA",
    "cohere": "Cohere",
    "tencent": "Tencent",
    "腾讯": "腾讯",
    "stepfun": "StepFun",
    "ai2": "Ai2",
    "ibm": "IBM",
    "ai21": "AI21 Labs",
    "reka": "Reka AI",
    "liquid": "Liquid AI",
    "upstage": "Upstage",
    "perplexity": "Perplexity",
    "amazon": "Amazon",
    "阿里巴巴": "阿里巴巴",
    "阿里": "阿里巴巴",
    "深度求索": "深度求索",
    "月之暗面": "月之暗面",
    "零一万物": "零一万物",
    "inclusionai": "InclusionAI",
    "institute of foundation models": "Institute of Foundation Models",
    "ifm": "Institute of Foundation Models",
    "openbmb": "OpenBMB",
    "nous research": "Nous Research",
    "nousresearch": "Nous Research",
    "thinking machines": "Thinking Machines",
    "thinkingmachines": "Thinking Machines",
    "lg ai research": "LG AI Research",
    "lgai": "LG AI Research",
    "reflection": "Reflection",
    "xiaomi": "Xiaomi",
    "小米": "小米",
    "小米集团": "小米集团",
    "swiss ai initiative": "Swiss AI Initiative",
    "swiss-ai": "Swiss AI Initiative",
    "nanbeige": "Nanbeige",
    "longcat": "LongCat",
    "motif technologies": "Motif Technologies",
    "motif": "Motif Technologies",
    "sarvam": "Sarvam AI",
    "kwaikat": "KwaiKAT",
    "inception-ai": "Inception AI",
    "inceptionai": "Inception AI",
    "inception": "Inception AI",
    "ant-group": "Ant Group",
    "antgroup": "Ant Group",
    "ant group": "Ant Group",
    "meituan": "Meituan",
    "美团": "美团",
    "iflytek": "iFlytek",
    "科大讯飞": "科大讯飞",
    "abacus.ai": "Abacus.AI",
    "abacus": "Abacus.AI",
    "稀宇科技": "稀宇科技",
    "allenai": "Ai2",
    "tii uae": "TII",
    "tii": "TII",
    "arcee ai": "Arcee AI",
    "arcee": "Arcee AI",
    "deep cogito": "Deep Cogito",
    "deepcogito": "Deep Cogito", "huggingface": "Hugging Face",
    "internlm": "InternLM", "snowflake": "Snowflake", "stability": "Stability AI",
    "openchat": "OpenChat", "dbrx": "DBRX",
}

VENDOR_LABELS = {
    "anthropic": "Anthropic", "openai": "OpenAI", "gemini": "Google",
    "meta": "Meta", "xai": "xAI", "qwen": "Alibaba", "deepseek": "DeepSeek",
    "moonshot": "Moonshot AI", "minimax": "MiniMax", "mistral": "Mistral AI",
    "zhipu": "Z.ai", "baidu": "Baidu", "doubao": "字节跳动", "yi": "01.AI",
    "microsoft": "Microsoft", "nvidia": "NVIDIA", "cohere": "Cohere",
    "tencent": "腾讯", "stepfun": "StepFun", "ai2": "Ai2", "ibm": "IBM",
    "ai21": "AI21 Labs", "reka": "Reka AI", "liquid": "Liquid AI",
    "upstage": "Upstage", "perplexity": "Perplexity", "amazon": "Amazon",
    "inclusionai": "InclusionAI", "ifm": "Institute of Foundation Models",
    "openbmb": "OpenBMB", "nousresearch": "Nous Research",
    "thinkingmachines": "Thinking Machines", "lg": "LG AI Research",
    "reflection": "Reflection", "xiaomi": "Xiaomi", "swissai": "Swiss AI Initiative",
    "nanbeige": "Nanbeige", "longcat": "LongCat", "motif": "Motif Technologies",
    "sarvam": "Sarvam AI", "kwaikat": "KwaiKAT", "inception": "Inception AI",
    "antgroup": "Ant Group", "meituan": "美团", "iflytek": "iFlytek",
    "abacus": "Abacus.AI", "tii": "TII", "arcee": "Arcee AI",
    "deepcogito": "Deep Cogito",
}

NAME_VENDOR_HINTS = [
    ("claude", "anthropic"), ("gpt", "openai"), ("gemini", "gemini"),
    ("gemma", "gemini"), ("llama", "meta"), ("muse", "meta"),
    ("qwen", "qwen"), ("deepseek", "deepseek"), ("kimi", "moonshot"),
    ("glm", "zhipu"), ("minimax", "minimax"), ("mistral", "mistral"),
    ("mixtral", "mistral"), ("phi", "microsoft"), ("yi-", "yi"),
    ("grok", "xai"), ("doubao", "doubao"), ("ernie", "baidu"),
    ("hunyuan", "tencent"), ("command", "cohere"), ("falcon", "tii"),
    ("olmo", "ai2"), ("jamba", "ai21"), ("nemotron", "nvidia"),
    ("granite", "ibm"), ("inkling", "thinkingmachines"), ("ling", "inclusionai"),
    ("longcat", "longcat"), ("step", "stepfun"),
    ("reka", "reka"), ("yi ", "yi"), ("tulu", "ai2"),
    ("trinity", "arcee"), ("smollm", "huggingface"),
    ("zephyr", "huggingface"), ("internlm", "internlm"),
    ("snowflake", "snowflake"), ("stablelm", "stability"),
    ("openchat", "openchat"), ("dbrx", "dbrx"), ("nous", "nousresearch"),
]

_LOCKS = {key: threading.Lock() for key in SOURCES}
_BACKGROUND_REFRESHING = set()
_BACKGROUND_GUARD = threading.Lock()
_CLIENT_LOCKS = {}
_CLIENT_LOCKS_GUARD = threading.Lock()


class FetchError(RuntimeError):
    pass


def _request(url: str, *, headers: dict | None = None, data: bytes | None = None,
             method: str = "GET", timeout: int = 90) -> bytes:
    h = {"User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "gzip, deflate"}
    if headers:
        h.update(headers)
    req = Request(url, data=data, headers=h, method=method)
    try:
        with urlopen(req, timeout=timeout) as response:
            raw = response.read()
            encoding = (response.headers.get("Content-Encoding") or "").lower().strip()
            if encoding == "gzip":
                raw = gzip.decompress(raw)
            elif encoding == "deflate":
                try:
                    raw = zlib.decompress(raw)
                except zlib.error:
                    raw = zlib.decompress(raw, -zlib.MAX_WBITS)
            return raw
    except HTTPError as exc:
        raise FetchError(f"HTTP {exc.code} from {url.split('?', 1)[0]}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise FetchError(f"无法连接数据源：{url.split('?', 1)[0]}") from exc


def _request_json(url: str, *, data: dict | None = None, headers: dict | None = None,
                  timeout: int = 90):
    payload = None
    h = dict(headers or {})
    if data is not None:
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        h.setdefault("Content-Type", "application/json")
    raw = _request(url, headers=h, data=payload, method="POST" if payload else "GET",
                   timeout=timeout)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise FetchError("数据源返回了无效 JSON") from exc


def _request_first(urls, *, headers: dict | None = None, timeout: int = 90) -> bytes:
    errors = []
    for url in urls:
        try:
            return _request(url, headers=headers, timeout=timeout)
        except FetchError as exc:
            errors.append(str(exc))
    raise FetchError("；".join(errors[-2:]) or "所有镜像均不可用")


def _clean_org(org: str | None) -> str:
    raw = (org or "").strip()
    if not raw:
        return ""
    key = raw.lower().strip()
    return ORG_DISPLAY.get(key, raw)


def _vendor_key(org: str | None, model_name: str = "") -> str:
    raw = (org or "").strip().lower()
    if raw in VENDOR_ALIASES:
        return VENDOR_ALIASES[raw]
    # For HF-style repository IDs, the owner is usually the vendor.
    if "/" in model_name:
        owner = model_name.split("/", 1)[0].strip().lower()
        if owner in VENDOR_ALIASES:
            return VENDOR_ALIASES[owner]
        return ""
    # Make a last attempt on a compact form (e.g. "Mistral AI" -> "mistral").
    compact = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", raw)
    if compact in VENDOR_ALIASES:
        return VENDOR_ALIASES[compact]
    if not raw and model_name:
        lowered = model_name.lower()
        for token, vendor in NAME_VENDOR_HINTS:
            if token in lowered:
                return vendor
    return ""


def _num(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "")
    if not text or text.lower() in {"n/a", "na", "none", "--", "-"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _item(name, org, score, model_name: str | None = None,
          metrics=None, details=None):
    vendor = _vendor_key(org, model_name or str(name or ""))
    display_org = _clean_org(org)
    if not display_org and vendor:
        display_org = VENDOR_LABELS.get(vendor, "")
    clean_metrics = []
    for metric in metrics or []:
        value = _num(metric.get("value"))
        if value is not None:
            clean_metrics.append({"label": str(metric.get("label", "")), "value": value})
    clean_details = []
    for detail in details or []:
        value = detail.get("value")
        if value is None:
            continue
        text = str(value).strip()
        if not text or text.lower() in {"n/a", "na", "none", "--"}:
            continue
        clean_details.append({"label": str(detail.get("label", "")), "value": text})
    return {
        "name": str(name or "").strip(),
        "org": display_org,
        "vendor": vendor,
        "score": _num(score),
        "metrics": clean_metrics,
        "details": clean_details,
    }


def _sort_items(items):
    return sorted(items, key=lambda x: (x["score"] is None, -(x["score"] or 0), x["name"].lower()))


# ---------------------------------------------------------------------------
# Source fetchers
# ---------------------------------------------------------------------------

def fetch_aa():
    """Artificial Analysis LLM leaderboard (Intelligence Index)."""
    raw = None
    errors = []
    override = _endpoint_override("aa")
    endpoint = override or DEFAULT_ENDPOINTS["aa"]
    if override:
        try:
            raw = _request(endpoint, timeout=90)
        except FetchError as exc:
            errors.append(str(exc))
    else:
        jina_urls = [
            "https://r.jina.ai/https://artificialanalysis.ai/leaderboards/models",
            "https://r.jina.ai/http://artificialanalysis.ai/leaderboards/models",
        ]
        for url in jina_urls:
            try:
                raw = _request(url, headers={"X-Return-Format": "html"}, timeout=120)
                break
            except FetchError as exc:
                errors.append(str(exc))
        if raw is None:
            # Some mainland networks can reach the site directly even when the
            # reader proxy is unavailable.
            try:
                raw = _request(endpoint, timeout=60)
            except FetchError as exc:
                errors.append(str(exc))
    if raw is None:
        raise FetchError("；".join(errors[-2:]) or "Artificial Analysis 不可访问")

    doc = html.fromstring(raw)
    rows = doc.xpath("//table//tr")[2:]
    items = []
    for row in rows:
        cells = row.xpath("./td")
        if len(cells) < 2:
            continue
        name = cells[0].text_content().strip()
        if not name:
            continue
        imgs = cells[0].xpath(".//img")
        org = (imgs[0].get("alt") or "").strip() if imgs else ""
        score = _num(cells[1].text_content())
        cell_text = [c.text_content().strip() for c in cells]
        details = [
            {"label": "智能指数", "value": cell_text[1] if len(cell_text) > 1 else None},
            {"label": "每任务成本", "value": cell_text[2] if len(cell_text) > 2 else None},
            {"label": "每任务耗时", "value": cell_text[3] if len(cell_text) > 3 else None},
            {"label": "首答延迟", "value": cell_text[4] if len(cell_text) > 4 else None},
            {"label": "上下文", "value": cell_text[5] if len(cell_text) > 5 else None},
        ]
        items.append(_item(name, org, score, details=details))
    if not items:
        raise FetchError("Artificial Analysis 表格解析为空")
    _record_endpoint("aa", endpoint)
    return {
        **SOURCES["aa"],
        "items": _sort_items(items),
        "count": len(items),
        "updatedAt": datetime.now().strftime("%Y-%m-%d"),
        "endpoint": endpoint,
    }


def fetch_oc():
    """OpenCompass official self-built LLM leaderboard."""
    override = _endpoint_override("oc")
    if override:
        endpoint = override
        raw = _request(endpoint, timeout=90)
        payload = json.loads(raw)
        updated_at = ""
    else:
        months = _request_json(
            "https://rank.opencompass.org.cn/gw/opencompass-be/api/v1/rank/listRankTableAvailableMonths",
            data={"rankingType": 0, "benchmarkType": 1},
            headers={"Origin": "https://rank.opencompass.org.cn",
                     "Referer": "https://rank.opencompass.org.cn/"},
        )
        entries = months.get("data") or []
        if not entries:
            raise FetchError("OpenCompass 没有返回可用月份")
        latest = entries[0]
        endpoint = "https://cdn.opencompass.org.cn/" + latest["fileName"]
        raw = _request(endpoint)
        payload = json.loads(raw)
        updated_at = latest.get("updateTime") or ""
    items = []
    for row in payload.get("OverallTable") or []:
        name = row.get("model")
        if not name:
            continue
        metrics = [
            {"label": "均分", "value": row.get("Average")},
            {"label": "知识", "value": row.get("Knowledge")},
            {"label": "推理", "value": row.get("Reasoning")},
            {"label": "数学", "value": row.get("Math")},
            {"label": "代码", "value": row.get("Code")},
        ]
        details = [
            {"label": "发布日期", "value": row.get("time")},
            {"label": "参数量", "value": row.get("num")},
            {"label": "类型", "value": row.get("chat_or_base")},
            {"label": "更新时间", "value": row.get("update_time")},
        ]
        items.append(_item(name, row.get("org"), row.get("Average"), metrics=metrics, details=details))
    if not items:
        raise FetchError("OpenCompass 榜单解析为空")
    _record_endpoint("oc", endpoint)
    return {
        **SOURCES["oc"],
        "items": _sort_items(items),
        "count": len(items),
        "updatedAt": updated_at,
        "endpoint": endpoint,
    }


def fetch_hf():
    """Hugging Face Open LLM Leaderboard data service.

    The original Space API is 5.8 MB and may be unreachable from mainland
    networks. The same data is available as a much smaller Parquet file on the
    Hub and on hf-mirror.com.
    """
    override = _endpoint_override("hf")
    endpoint = override or "https://hf-mirror.com/datasets/open-llm-leaderboard/contents/resolve/main/data/train-00000-of-00001.parquet"
    parquet_urls = [endpoint]
    if not override:
        parquet_urls.append("https://huggingface.co/datasets/open-llm-leaderboard/contents/resolve/main/data/train-00000-of-00001.parquet")
    items = []
    try:
        import pyarrow.parquet as pq
        raw = _request_first(parquet_urls, timeout=150)
        table = pq.read_table(io.BytesIO(raw))
        for row in table.to_pylist():
            name = row.get("fullname") or ""
            if not name:
                continue
            owner = name.split("/", 1)[0] if "/" in name else ""
            metrics = [
                {"label": "IFEval", "value": row.get("IFEval")},
                {"label": "BBH", "value": row.get("BBH")},
                {"label": "MATH", "value": row.get("MATH Lvl 5")},
                {"label": "GPQA", "value": row.get("GPQA")},
                {"label": "MUSR", "value": row.get("MUSR")},
                {"label": "MMLU-PRO", "value": row.get("MMLU-PRO")},
            ]
            details = [
                {"label": "参数量", "value": row.get("#Params (B)")},
                {"label": "架构", "value": row.get("Architecture")},
                {"label": "上传日期", "value": row.get("Upload To Hub Date")},
            ]
            items.append(_item(name, owner, row.get("Average ⬆️"), name,
                               metrics=metrics, details=details))
    except Exception:
        items = []

    if not items:
        # Last-resort fallback: the Space JSON API (large but still usable).
        raw = _request(
            "https://open-llm-leaderboard-open-llm-leaderboard.hf.space/api/leaderboard/formatted",
            timeout=180,
        )
        for row in json.loads(raw):
            model = row.get("model") or {}
            name = model.get("name") or ""
            if not name:
                continue
            owner = name.split("/", 1)[0] if "/" in name else ""
            items.append(_item(name, owner, model.get("average_score"), name))

    if not items:
        raise FetchError("Hugging Face 榜单解析为空")
    _record_endpoint("hf", endpoint)
    return {
        **SOURCES["hf"],
        "items": _sort_items(items),
        "count": len(items),
        "updatedAt": datetime.now().strftime("%Y-%m-%d"),
        "endpoint": endpoint,
    }


def fetch_lmsys():
    """LMSYS Arena overall text leaderboard, published on Hugging Face."""
    try:
        import pyarrow.compute as pc
        import pyarrow.parquet as pq
    except Exception as exc:  # pragma: no cover - dependency error path
        raise FetchError("缺少 pyarrow，请运行 .venv/bin/pip install -r requirements.txt") from exc

    override = _endpoint_override("lmsys")
    endpoint = override or "https://hf-mirror.com/datasets/lmarena-ai/leaderboard-dataset/resolve/main/text/latest-00000-of-00001.parquet"
    urls = [endpoint]
    if not override:
        urls.append("https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/resolve/main/text/latest-00000-of-00001.parquet")
    raw = _request_first(urls, timeout=120)
    table = pq.read_table(io.BytesIO(raw))
    overall = table.filter(pc.equal(table["category"], "overall"))
    rows = overall.to_pylist()
    items = []
    updated = ""
    for row in rows:
        name = row.get("model_name") or ""
        if not name:
            continue
        org = row.get("organization") or ""
        details = [
            {"label": "投票数", "value": row.get("vote_count")},
            {"label": "置信区间", "value": f"{row.get('rating_lower'):.1f} – {row.get('rating_upper'):.1f}" if row.get("rating_lower") is not None and row.get("rating_upper") is not None else None},
            {"label": "发布日期", "value": row.get("leaderboard_publish_date")},
            {"label": "许可", "value": row.get("license")},
        ]
        items.append(_item(name, org, row.get("rating"), name, details=details))
        publish_date = row.get("leaderboard_publish_date") or ""
        if publish_date > updated:
            updated = publish_date
    if not items:
        raise FetchError("LMSYS Arena 榜单解析为空")
    _record_endpoint("lmsys", endpoint)
    return {
        **SOURCES["lmsys"],
        "items": _sort_items(items),
        "count": len(items),
        "updatedAt": updated,
        "endpoint": endpoint,
    }


def _livebench_metadata(js: str):
    meta = {}
    pattern = re.compile(r'"([^"]+)":\{displayName:"([^"]+)",organization:"([^"]+)"')
    for slug, display, org in pattern.findall(js):
        meta[slug] = (display, org)
    return meta


def _livebench_release(js: str) -> str:
    arrays = re.findall(r'\["20\d{6}"(?:,"20\d{6}")*\]', js)
    if not arrays:
        raise FetchError("未能识别 LiveBench 数据版本")
    try:
        return json.loads(arrays[-1])[-1]
    except (ValueError, IndexError) as exc:
        raise FetchError("未能识别 LiveBench 数据版本") from exc


def fetch_livebench():
    """LiveBench current release. Overall is re-computed with site weights."""
    index = _request("https://livebench.ai/", timeout=45).decode("utf-8", "replace")
    match = re.search(r'src="([^"]*static/js/main\.[^"]+\.js)"', index)
    if not match:
        raise FetchError("未能找到 LiveBench 前端脚本")
    script_src = match.group(1)
    if script_src.startswith("./"):
        script_src = script_src[2:]
    js = _request("https://livebench.ai/" + script_src.lstrip("/"), timeout=120).decode("utf-8", "replace")
    release = _livebench_release(js)
    meta = _livebench_metadata(js)

    category_payload = json.loads(_request(
        f"https://livebench.ai/data/{release}/categories.json", timeout=45
    ))
    weights_by_label = category_payload.get("_overall_weights") or {}
    weighted_columns = {}
    for label, columns in category_payload.items():
        if label.startswith("_") or not isinstance(columns, list):
            continue
        weight = float(weights_by_label.get(label, 1))
        for column in columns:
            weighted_columns[column] = weight

    endpoint = _endpoint_override("livebench") or f"https://livebench.ai/data/{release}/table.csv"
    csv_raw = _request(endpoint, timeout=45).decode("utf-8", "replace")
    rows = list(csv.DictReader(io.StringIO(csv_raw)))
    items = []
    suite_labels = {
        "long_agentic": "Long Agentic", "reasoning": "Reasoning", "coding": "Coding",
        "browser": "Browser", "data_analysis": "Data Analysis", "research": "Research",
        "design": "Design",
    }
    for row in rows:
        slug = row.get("model") or ""
        numerator = 0.0
        denominator = 0.0
        metrics = []
        for column, weight in weighted_columns.items():
            value = _num(row.get(column))
            if value is None:
                continue
            numerator += value * weight
            denominator += weight
            metrics.append({"label": suite_labels.get(column, column.replace("_", " ").title()),
                            "value": value})
        if denominator == 0:
            continue
        display, org = meta.get(slug, (slug.replace("-", " ").title(), ""))
        details = [{"label": "版本", "value": f"{release[:4]}-{release[4:6]}-{release[6:8]}"}]
        items.append(_item(display, org, numerator / denominator, slug,
                           metrics=metrics, details=details))
    if not items:
        raise FetchError("LiveBench 榜单解析为空")
    pretty_date = f"{release[:4]}-{release[4:6]}-{release[6:8]}"
    _record_endpoint("livebench", endpoint)
    return {
        **SOURCES["livebench"],
        "items": _sort_items(items),
        "count": len(items),
        "updatedAt": pretty_date,
        "endpoint": endpoint,
    }


def fetch_superclue():
    """SuperCLUE General leaderboard, latest monthly XLSX."""
    now = datetime.now()
    override = _endpoint_override("superclue")
    selected = None
    if override:
        raw = _request(override, timeout=60)
        selected = (now.year, now.month, raw)
        endpoint = override
    else:
        for back in range(0, 18):
            year = now.year
            month = now.month - back
            while month <= 0:
                month += 12
                year -= 1
            filename = quote(f"{year}年{month}月.xlsx")
            url = "https://www.superclueai.com/data/generalboard/" + filename
            try:
                raw = _request(url, timeout=35)
            except FetchError:
                continue
            selected = (year, month, raw)
            endpoint = url
            break
    if selected is None:
        raise FetchError("未找到 SuperCLUE 月度榜单文件")
    year, month, raw = selected
    workbook = openpyxl.load_workbook(io.BytesIO(raw), data_only=True, read_only=True)
    worksheet = workbook.worksheets[0]
    header = [str(cell.value or "").strip() for cell in next(worksheet.iter_rows(min_row=1, max_row=1))]
    try:
        name_index = header.index("模型名称")
        org_index = header.index("机构")
        score_index = header.index("总分")
    except ValueError as exc:
        raise FetchError("SuperCLUE 表格结构发生变化") from exc
    detail_columns = [
        ("总参数量", header.index("总参数量") if "总参数量" in header else None),
        ("激活参数", header.index("激活参数") if "激活参数" in header else None),
        ("开/闭源", header.index("开/闭源") if "开/闭源" in header else None),
    ]
    metric_columns = []
    for index, label in enumerate(header):
        if index <= score_index:
            continue
        metric_columns.append((label, index))
    items = []
    for row in worksheet.iter_rows(min_row=2, values_only=True):
        if len(row) <= max(name_index, org_index, score_index):
            continue
        name = row[name_index]
        score = _num(row[score_index])
        if not name or score is None:
            continue
        metrics = [{"label": label, "value": row[index]}
                   for label, index in metric_columns if index < len(row)]
        details = [{"label": label, "value": row[index]}
                   for label, index in detail_columns if index is not None and index < len(row)]
        details.append({"label": "榜单月份", "value": f"{year}-{month:02d}"})
        items.append(_item(name, row[org_index], score, metrics=metrics, details=details))
    if not items:
        raise FetchError("SuperCLUE 榜单解析为空")
    _record_endpoint("superclue", endpoint)
    return {
        **SOURCES["superclue"],
        "items": _sort_items(items),
        "count": len(items),
        "updatedAt": f"{year}-{month:02d}",
        "endpoint": endpoint,
    }


FETCHERS = {
    "aa": fetch_aa,
    "oc": fetch_oc,
    "hf": fetch_hf,
    "lmsys": fetch_lmsys,
    "livebench": fetch_livebench,
    "superclue": fetch_superclue,
}


# ---------------------------------------------------------------------------
# Cache + HTTP server
# ---------------------------------------------------------------------------

def _cache_file(key: str) -> Path:
    return CACHE_DIR / f"{key}.json"


def _fallback_file(key: str) -> Path:
    return FALLBACK_DIR / f"{key}.json"


def _read_fallback(key: str):
    path = _fallback_file(key)
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        return None
    return payload


def _write_fallback(key: str, payload: dict):
    path = _fallback_file(key)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _read_cache(key: str):
    path = _cache_file(key)
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        return None
    return payload


def _write_cache(key: str, payload: dict):
    path = _cache_file(key)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _fetch_and_store(key: str) -> dict:
    payload = dict(FETCHERS[key]())
    payload["source"] = key
    payload["fetchedAt"] = datetime.now().astimezone().isoformat(timespec="seconds")
    payload["_cachedAt"] = time.time()
    payload.pop("stale", None)
    payload.pop("fallback", None)
    payload.pop("error", None)
    _write_cache(key, payload)
    _write_fallback(key, payload)
    return payload


def _refresh_in_background(key: str):
    """Refresh a data source without making the page wait for the network."""
    with _BACKGROUND_GUARD:
        if key in _BACKGROUND_REFRESHING:
            return
        _BACKGROUND_REFRESHING.add(key)

    def runner():
        try:
            with _LOCKS[key]:
                _fetch_and_store(key)
        except Exception:
            # Keep the last good cache/fallback; a later refresh can retry.
            pass
        finally:
            with _BACKGROUND_GUARD:
                _BACKGROUND_REFRESHING.discard(key)

    threading.Thread(target=runner, name=f"refresh-{key}", daemon=True).start()


def get_ranking(key: str, force: bool = False) -> dict:
    if key not in FETCHERS:
        raise KeyError(key)

    with _LOCKS[key]:
        cached = _read_cache(key)
        now = time.time()
        if cached and not force:
            cached_at = float(cached.get("_cachedAt") or 0)
            if now - cached_at < CACHE_TTL_SECONDS:
                return cached
            # Stale-while-revalidate: return instantly and refresh behind the
            # scenes. This keeps the UI usable on mainland networks where a
            # source or proxy may hang.
            _refresh_in_background(key)
            return cached

        if not force:
            fallback = _read_fallback(key)
            if fallback:
                _refresh_in_background(key)
                payload = dict(fallback)
                payload["stale"] = True
                payload["fallback"] = True
                payload["error"] = "正在后台尝试更新"
                return payload

        try:
            return _fetch_and_store(key)
        except Exception as exc:
            if cached:
                payload = dict(cached)
                payload["stale"] = True
                payload["error"] = str(exc)
                return payload
            fallback = _read_fallback(key)
            if fallback:
                payload = dict(fallback)
                payload["stale"] = True
                payload["fallback"] = True
                payload["error"] = str(exc)
                return payload
            raise


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR), **kwargs)

    def _send_json(self, status: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/rankings":
            self._send_json(200, {
                "sources": [
                    {"key": key, **{k: v for k, v in meta.items() if k != "items"}}
                    for key, meta in SOURCES.items()
                ]
            })
            return
        if parsed.path == "/api/source-config":
            self._send_json(200, _source_config_payload())
            return
        if parsed.path.startswith("/api/rankings/"):
            key = parsed.path[len("/api/rankings/"):].strip("/")
            if key not in FETCHERS:
                self._send_json(404, {"error": "unknown source", "source": key})
                return
            force = parse_qs(parsed.query).get("refresh", ["0"])[0] in {"1", "true", "yes"}
            try:
                payload = get_ranking(key, force=force)
            except Exception as exc:
                self._send_json(502, {
                    "error": str(exc),
                    "source": key,
                    "title": SOURCES[key]["title"],
                })
                return
            self._send_json(200, payload)
            return
        return super().do_GET()


    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/source-config":
            self._send_json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length") or "0")
            body = self.rfile.read(length) if length else b"{}"
            data = json.loads(body.decode("utf-8"))
            key = str(data.get("tab") or "").strip()
            endpoint = str(data.get("endpoint") or "").strip()
            if key not in SOURCES:
                raise ValueError("unknown source")
            if endpoint:
                target = urlparse(endpoint)
                if target.scheme not in {"http", "https"} or not target.netloc:
                    raise ValueError("invalid endpoint")
            with _ENDPOINT_LOCK:
                config = _load_endpoint_config()
                overrides = config.setdefault("overrides", {})
                if endpoint:
                    overrides[key] = endpoint
                else:
                    overrides.pop(key, None)
                _save_endpoint_config(config)
            try:
                _cache_file(key).unlink(missing_ok=True)
            except OSError:
                pass
            self._send_json(200, _source_config_payload())
        except Exception as exc:
            self._send_json(400, {"error": str(exc)})

    def end_headers(self):
        if self.path.endswith((".html", "/")) or self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, fmt, *args):
        # Keep the console focused on API errors and startup.
        if self.path.startswith("/api/"):
            super().log_message(fmt, *args)


def main():
    host = "127.0.0.1"
    port = 8901
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Synapse 已启动: http://{host}:{port}/")
    print("榜单接口: /api/rankings/<aa|oc|hf|lmsys|livebench|superclue>")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
