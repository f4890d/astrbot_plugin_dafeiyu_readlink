# -*- coding: utf-8 -*-
"""读链接：让她真的能看见一篇公众号文章 / 网页，而不是凭标题编。

两个入口共用一个取数层（api.fetch_articles）：
  - 工具 read_link(url_or_text, mode)  —— 对话里她自己调
  - 命令 /读文章 <链接>               —— 主人手动触发

红线写在实现里而不是文档里：
  - 没链接就不动（no_target）
  - 读不到就照实说（http_/network/empty），不补摘要
  - 折叠了就说折叠（truncated）
"""

import asyncio
import re

from astrbot import logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star
from astrbot.core.config.astrbot_config import AstrBotConfig

from . import api as A

TOTAL_CHARS = 8000


class DafeiyuReadLink(Star):
    def __init__(self, context: Context, config: AstrBotConfig = None):
        super().__init__(context)
        self.conf = config

    def _enabled(self) -> bool:
        try:
            return bool((self.conf or {}).get("enable", True))
        except Exception:
            return True

    # ---------- 渲染 ----------
    @staticmethod
    def _render(result: dict) -> str:
        err = str(result.get("error") or "")
        arts = result.get("articles") or []

        if not result.get("ok"):
            if err == "no_target":
                return "我这边没看到链接——把文章链接或者标题发我，我不猜。"
            if err == "network":
                return "链接打不开，网络层就断了，你那边点开看看？"
            if err.startswith("http_"):
                return f"链接打得开，但服务端回 {err[5:]}，不是我这边的问题。"
            if err == "blocked":
                return "链接回的是「参数错误 / 请在微信客户端打开」这类页面，不是正文——多半链接失效或被拦了，我没读到。"
            if err == "empty":
                return "打开了，但正文是空的（可能要登录或验证），我不猜里面写了什么。"
            if err == "fetch_failed":
                return "读链接的时候出了点问题，这篇没读到，我不瞎编。"
            return f"这篇没读到（{err or '未知原因'}），我不瞎编。"

        if not arts:
            return "打开了，但没抓到正文——可能是折叠页或者要登录，我只能说没读到。"

        lines = []
        for i, a in enumerate(arts, 1):
            title = a.get("title") or "（无标题）"
            body = a.get("body") or ""
            lines.append(f"{i}. {title}\n{body}" if body else f"{i}. {title}")

        head = "（只看到前几篇/前面一段，后面折起来了）\n" if result.get("truncated") else ""
        text = head + "\n\n".join(lines)
        if len(text) > TOTAL_CHARS:
            text = text[:TOTAL_CHARS] + f"\n（后面还有约 {len(text) - TOTAL_CHARS} 字，折起来了）"
        return text

    async def _fetch(self, text: str, mode: str) -> dict:
        try:
            return await asyncio.to_thread(A.fetch_articles, text=text, mode=mode)
        except Exception as e:  # noqa: BLE001
            logger.warning("[readlink] 取链接出错：%s", type(e).__name__)
            return {"ok": False, "error": "fetch_failed", "articles": [], "truncated": False}

    # ---------- 工具 ----------
    @filter.llm_tool(name="read_link")
    async def read_link(self, event: AstrMessageEvent, url_or_text: str, mode: str = "body"):
        """读一个链接的标题和正文。

        主人发了公众号文章、新闻、网页链接，而你确实需要知道里面写了什么时才用。
        没有链接就不要调用——不要根据标题猜内容。

        Args:
            url_or_text(string): 文章链接，或含链接的一段话
            mode(string): body 连正文一起读；title 只要标题
        """
        if not self._enabled():
            return "读链接的开关关着，我没去读。"
        result = await self._fetch(str(url_or_text or ""), mode)
        logger.info(
            "[readlink] 读链接：ok=%s error=%s 篇数=%d truncated=%s",
            result.get("ok"), result.get("error"), len(result.get("articles") or []),
            result.get("truncated"),
        )
        return self._render(result)

    # ---------- 命令 ----------
    @filter.command("读文章")
    async def read_article_cmd(self, event: AstrMessageEvent):
        if not self._enabled():
            yield event.plain_result("读链接的开关关着，没去读。")
            return
        raw = re.sub(r"^/?读文章\s*", "", (event.message_str or "").strip())
        if not raw:
            yield event.plain_result("用法：/读文章 <链接>，一次最多三篇。")
            return
        yield event.plain_result(self._render(await self._fetch(raw, "body")))
