# -*- coding: utf-8 -*-
"""读链接插件的自测：不依赖 AstrBot 本体，只测取数层与渲染。

跑法：
    python -X utf8 test_readlink.py

前 6 条离线（不联网），最后 2 条要联网（example.com），连不上就跳过不算失败。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import api as A  # noqa: E402

FAILED = []


def check(name, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + f"{name}: {got!r}" + ("" if ok else f" != {want!r}"))
    if not ok:
        FAILED.append(name)


def main():
    print("== 离线：形状与红线 ==")

    r = A.fetch_articles(text="帮我看下这个，没别的")
    check("没链接 → ok", r["ok"], False)
    check("没链接 → error", r["error"], "no_target")
    check("没链接 → articles", r["articles"], [])

    r = A.fetch_articles(text="u-1 和 u-2 是假的")
    check("假链接 → ok", r["ok"], False)
    check("假链接 → error", r["error"], "no_target")

    r = A.fetch_articles(text="")
    check("空输入 → error", r["error"], "no_target")

    r = A.fetch_articles(urls=["ftp://x/y"])
    check("非 http → error", r["error"], "no_target")

    picked, over = A.pick_urls(None, "a https://a.com/x b https://b.com/y c https://c.com/z d https://d.com/w")
    check("最多取三篇", len(picked), 3)
    check("超量标记 truncated", over, True)

    got, over = A.pick_urls(None, "看 https://a.com/x 和 https://a.com/x")
    check("同一链接去重", got, ["https://a.com/x"])
    check("去重不算截断", over, False)

    print("== 离线：拦截页与空页 ==")
    check("参数错误页被认出", bool(A._looks_blocked("", "参数错误 ： ， ， ，")), True)
    check("微信客户端提示被认出", bool(A._looks_blocked("请在微信客户端打开链接", "")), True)
    check("正常页面不被误判", A._looks_blocked("<html>正文</html>", "这是一篇正常文章，内容很长" * 20), "")
    check("min_chars 常量合理", A.MIN_CHARS >= 100, True)

    print("== 联网：真取一篇（连不上就跳过） ==")
    r = A.fetch_articles(text="https://example.com", mode="body")
    if not r["ok"] and r["error"] == "network":
        print("  跳过：这台机器连不上 example.com")
    else:
        check("example → ok", r["ok"], True)
        check("example → 一篇", len(r["articles"]), 1)
        check("example → 有标题", bool(r["articles"][0]["title"]), True)
        check("example → 有正文", len(r["articles"][0]["body"]) > 20, True)

        t = A.fetch_articles(text="https://example.com", mode="title")
        check("title 模式不取正文", t["articles"][0]["body"], "")

    print()
    if FAILED:
        print(f"失败 {len(FAILED)} 条：{FAILED}")
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
