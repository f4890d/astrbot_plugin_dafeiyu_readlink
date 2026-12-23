# -*- coding: utf-8 -*-
"""取数层：把一个链接读成「标题 + 正文」。

这一层只负责取和交，不负责判断值不值得读、也不做摘要——
压不压、压多少留在对话里做，因为压过的结论没法追溯。

返回形状固定，调用方只需要判三种情况：
    {"ok": True,  "articles": [...], "truncated": False, "error": ""}
    {"ok": True,  "articles": [],    "truncated": False, "error": "empty"}
    {"ok": False, "articles": [],    "truncated": False, "error": "http_404"}

error 用码不用中文，因为中文报错没法判，也没法告诉用户
「是接口挂了还是本来就没有」。
"""

from __future__ import annotations

import re
from typing import Any, Iterable

import httpx

URL_RE = re.compile(r"https?://[^\s<>\"'）)\]】]+", re.I)
MAX_URLS = 3
MAX_CHARS = 6000
TIMEOUT = 20.0
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)

_SKIP_TAGS = re.compile(r"<(script|style|noscript)[^>]*>.*?</\1>", re.S | re.I)

# 公众号/新闻站拿不到正文时，返回的是 200 的错误页而不是 4xx。
# 这类页面短、还带固定话术，按「不是正文」处理，别把「参数错误」当成文章递给她。
MIN_CHARS = 120
BLOCK_PHRASES = (
    "参数错误",
    "该内容已被发布者删除",
    "此内容因违规无法查看",
    "环境异常",
    "请在微信客户端打开链接",
    "访问过于频繁",
    "去微信打开",
)


def _looks_blocked(html: str, body: str) -> str:
    """返回命中的拦截话术；没命中返回空串。"""
    probe = (body or "")[:400] + (html or "")[:4000]
    for phrase in BLOCK_PHRASES:
        if phrase in probe:
            return phrase
    return ""


def pick_urls(urls: Iterable[str] | None, text: str = "") -> tuple[list[str], bool]:
    """从参数和原文里挑链接。返回 (要读的链接, 是否被截断)。"""
    found: list[str] = []
    for u in urls or []:
        if isinstance(u, str) and u.strip():
            found.append(u.strip())
    if text:
        found.extend(URL_RE.findall(text))

    clean: list[str] = []
    for u in found:
        if not u.lower().startswith(("http://", "https://")):
            continue
        if u not in clean:
            clean.append(u)
    return clean[:MAX_URLS], len(clean) > MAX_URLS


def _text_of(html: str, mode: str) -> str:
    if mode == "title":
        return ""
    try:
        from bs4 import BeautifulSoup
    except Exception:
        body = _SKIP_TAGS.sub(" ", html)
        body = re.sub(r"<[^>]+>", " ", body)
        return re.sub(r"\s+", " ", body).strip()

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    node = soup.find("div", id="js_content") or soup.find("article") or soup.body or soup
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()


def _title_of(html: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    if m:
        return re.sub(r"\s+", " ", m.group(1)).strip()
    return ""


def fetch_one(url: str, mode: str = "body", timeout: float = TIMEOUT) -> dict[str, Any]:
    try:
        r = httpx.get(
            url,
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"},
        )
    except httpx.HTTPError:
        return {"ok": False, "error": "network", "article": None, "truncated": False}

    if r.status_code >= 400:
        return {"ok": False, "error": f"http_{r.status_code}", "article": None, "truncated": False}

    html = r.text or ""
    body = _text_of(html, mode)

    if mode != "title":
        hit = _looks_blocked(html, body)
        if hit:
            return {"ok": False, "error": "blocked", "article": None, "truncated": False}
        if len(body) < MIN_CHARS:
            return {"ok": False, "error": "empty", "article": None, "truncated": False}

    cut = len(body) > MAX_CHARS
    if cut:
        body = body[:MAX_CHARS]

    art = {
        "url": str(r.url),
        "title": _title_of(html),
        "body": body,
    }
    return {"ok": True, "error": "", "article": art, "truncated": cut}


def fetch_articles(
    link_context: Any = None,
    text: str = "",
    urls: Iterable[str] | None = None,
    mode: str = "body",
) -> dict[str, Any]:
    """读链接。mode="title" 只拿标题，mode="body" 连正文一起拿。"""
    mode = "title" if str(mode).lower().startswith("title") else "body"
    targets, over = pick_urls(urls, text or "")

    if link_context and not targets:
        targets, over = pick_urls(None, str(link_context))

    if not targets:
        return {"ok": False, "error": "no_target", "articles": [], "truncated": False}

    arts: list[dict[str, Any]] = []
    err = ""
    cut = over
    for u in targets:
        got = fetch_one(u, mode)
        if got["ok"]:
            arts.append(got["article"])
        else:
            err = err or got["error"]
        cut = cut or got["truncated"]

    if not arts and err:
        return {"ok": False, "error": err, "articles": [], "truncated": cut}
    return {
        "ok": True,
        "error": "" if arts else "empty",
        "articles": arts,
        "truncated": cut,
    }
