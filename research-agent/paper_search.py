"""OpenAlex 学术文献检索与来源信息整理。"""
import os
import html
import re

import requests


def failure_description(exc):
    # 不输出请求 URL，避免 API Key 出现在日志中。
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return f"HTTP {exc.response.status_code}"
    if isinstance(exc, requests.Timeout):
        return "请求超时"
    if isinstance(exc, requests.ConnectionError):
        return "连接失败"
    return type(exc).__name__


def abstract_text(index):
    if not isinstance(index, dict):
        return ""
    words = [(pos, word) for word, positions in index.items()
             if isinstance(positions, list) for pos in positions if isinstance(pos, int)]
    return html.unescape(" ".join(word for _, word in sorted(words)))


def search_openalex(query, limit=5):
    params = {"search": query, "per-page": limit, "filter": "has_abstract:true,is_retracted:false"}
    key = os.getenv("OPENALEX_API_KEY")
    if key:
        params["api_key"] = key
    try:
        response = requests.get("https://api.openalex.org/works", params=params, timeout=25)
        response.raise_for_status()
        works = response.json().get("results", [])
    except (requests.RequestException, ValueError) as exc:
        return [], [f"OpenAlex 检索失败（{failure_description(exc)}）。"]
    papers = []
    seen = set()
    for work in works:
        ident = work.get("doi") or work.get("id")
        abstract = abstract_text(work.get("abstract_inverted_index"))
        if not ident or ident in seen or not abstract or work.get("is_retracted"):
            continue
        seen.add(ident)
        location = work.get("primary_location") or {}
        venue = location.get("source") or {}
        papers.append({
            "title": work.get("display_name") or "未命名文献",
            "source": ident, "text": abstract[:5000], "kind": "scholarly", "provider": "OpenAlex",
            "year": work.get("publication_year"), "work_type": work.get("type"),
            "venue": venue.get("display_name"), "doi": work.get("doi"),
            "open_access": (work.get("open_access") or {}).get("is_oa"),
        })
    return papers, []


def search_crossref(query, limit=5):
    try:
        response = requests.get("https://api.crossref.org/works", params={
            "query.bibliographic": query, "filter": "has-abstract:true",
            "rows": limit}, timeout=25, headers={"User-Agent": "ResearchLearningAgent/1.0"})
        response.raise_for_status()
        works = response.json().get("message", {}).get("items", [])
    except (requests.RequestException, ValueError) as exc:
        return [], [f"Crossref 检索失败（{failure_description(exc)}）。"]
    papers = []
    seen = set()
    for work in works:
        doi = work.get("DOI")
        abstract = html.unescape(re.sub(r"<[^>]+>", " ", work.get("abstract") or ""))
        abstract = " ".join(abstract.split())
        if not doi or doi in seen or not abstract:
            continue
        seen.add(doi)
        dates = (work.get("published") or {}).get("date-parts") or [[]]
        venue = work.get("container-title") or []
        papers.append({"title": html.unescape((work.get("title") or ["未命名文献"])[0]),
                       "source": "https://doi.org/" + doi, "text": abstract[:5000],
                       "kind": "scholarly", "provider": "Crossref", "doi": doi,
                       "year": dates[0][0] if dates and dates[0] else None,
                       "work_type": work.get("type"), "venue": venue[0] if venue else None})
    return papers, []


def search_papers(query, limit=5):
    papers, warnings = search_openalex(query, limit)
    if papers:
        return papers, warnings
    fallback, errors = search_crossref(query, limit)
    if fallback:
        return fallback, warnings + ["已使用 Crossref 备用检索。"] + errors
    return [], warnings + errors
