"""聯網搜尋（知識庫找不到資料時，才呼叫這裡）。

回傳結構統一為 [{title, url, snippet}]，方便放進提示詞當作參考資料。

優先順序：
  1. 若設定 Tavily API key → 使用 Tavily（品質最佳）。
  2. 否則 DuckDuckGo Instant Answer（免金鑰）＋ Wikipedia 搜尋（免金鑰、支援中文）。
"""
import re

import requests

import config


def web_search(query, limit=None):
    """聯網搜尋，回傳 [{title, url, snippet}]；失敗或無結果回傳 []。"""
    limit = limit or config.WEB_SEARCH_LIMIT

    if config.WEB_SEARCH_PROVIDER == "tavily" and config.TAVILY_API_KEY:
        results = _tavily(query, limit)
        if results:
            return results

    results = _duckduckgo(query, limit) + _wikipedia(query, limit)

    # 去重、過濾空片段
    seen, out = set(), []
    for r in results:
        if not r.get("snippet"):
            continue
        key = r.get("url") or r.get("title")
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out[:limit]


def _tavily(query, limit):
    try:
        resp = requests.post(
            "https://api.tavily.com/search",
            json={"api_key": config.TAVILY_API_KEY, "query": query, "max_results": limit, "search_depth": "basic"},
            timeout=config.WEB_SEARCH_TIMEOUT,
        )
        if resp.status_code != 200:
            return []
        return [
            {"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")}
            for r in resp.json().get("results", [])[:limit]
        ]
    except requests.exceptions.RequestException:
        return []


def _duckduckgo(query, limit):
    try:
        resp = requests.get(
            "https://api.duckduckgo.com/",
            params={"q": query, "format": "json", "no_html": 1, "skip_disambig": 1, "t": "junqiao-ai"},
            timeout=config.WEB_SEARCH_TIMEOUT,
        )
        if resp.status_code != 200:
            return []
        data = resp.json()
        results = []
        if data.get("AbstractText"):
            results.append({
                "title": data.get("Heading") or query,
                "url": data.get("AbstractURL") or "",
                "snippet": data["AbstractText"],
            })
        for topic in (data.get("RelatedTopics") or [])[:limit]:
            if isinstance(topic, dict) and topic.get("Text"):
                results.append({
                    "title": query,
                    "url": topic.get("FirstURL") or "",
                    "snippet": topic["Text"],
                })
        return results[:limit]
    except (requests.exceptions.RequestException, ValueError):
        return []


def _wikipedia(query, limit):
    """中文維基百科搜尋（免金鑰），適合教育類查詢。"""
    try:
        resp = requests.get(
            "https://zh.wikipedia.org/w/api.php",
            params={
                "action": "query", "list": "search", "srsearch": query,
                "format": "json", "srlimit": limit, "srprop": "snippet",
            },
            headers={"User-Agent": "junqiao-ai/1.0 (education platform)"},
            timeout=config.WEB_SEARCH_TIMEOUT,
        )
        if resp.status_code != 200:
            return []
        results = resp.json().get("query", {}).get("search", [])
        out = []
        for r in results:
            title = r.get("title", "")
            snippet = re.sub(r"<[^>]+>", "", r.get("snippet", "")).strip()
            url = "https://zh.wikipedia.org/wiki/" + title.replace(" ", "_")
            out.append({"title": title, "url": url, "snippet": snippet})
        return out
    except (requests.exceptions.RequestException, ValueError):
        return []
