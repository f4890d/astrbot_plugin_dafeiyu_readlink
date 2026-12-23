# astrbot_plugin_dafeiyu_readlink · 读链接

让聊天机器人**真的读到**公众号文章、新闻和普通网页：返回「标题 + 正文」，读不到就照实说，不按标题瞎编。

## 为什么写它

模型收到一个链接，最常见的做法是**按 URL 或标题猜内容**——猜得有模有样，其实一个字没看。
这个插件把「读这篇」变成一次真实的取数动作：

- 对话里她自己调用工具 `read_link(url_or_text, mode)`；
- 主人也可以 `/读文章 <链接>` 手动触发；
- 最多一次读三篇；每篇正文默认截到 6000 字，拼出来的上下文总上限 8000 字（超了明说「折起来了」）；
- 拿到「参数错误」「请在微信客户端打开链接」这类拦截页、正文为空、HTTP 4xx/5xx、网络断开，都明说没读到，**不补摘要**。

## 安装

1. 把整个目录放进 `AstrBot/data/plugins/astrbot_plugin_dafeiyu_readlink/`。
2. 重启 AstrBot（或在插件管理里启用）。工具会出现在支持 LLM 工具的会话里；如果用了**人格工具白名单**，记得把 `read_link` 加进去。
3. 依赖：`httpx`（AstrBot 已自带）。`beautifulsoup4` 可选；没有就退回正则剥标签。

## 配置

| 键 | 默认 | 说明 |
| --- | --- | --- |
| `enable` | `true` | 关掉后 `read_link` 工具和 `/读文章` 都只回一句开关关着，不联网 |

## 输出形状

取数层 `api.fetch_articles()` 返回固定结构，`error` 用码不用中文：

```python
{"ok": True,  "articles": [...], "truncated": False, "error": ""}
{"ok": True,  "articles": [],    "truncated": False, "error": "empty"}
{"ok": False, "articles": [],    "truncated": False, "error": "http_404"}   # network / blocked / no_target / fetch_failed
```

## 设计上的几个小决定

- **取数和判断分开**：`api.py` 只管取和交，`main.py` 管渲染和红线。截不截断、要不要摘要留在对话里做，因为压过的结论没法追溯。
- **拦截页按「不是正文」处理**：200 却短、还带固定话术的页面（参数错误、访问过于频繁、去微信打开…）归成 `blocked`，不递给她。
- **fetch 放到线程里**：`asyncio.to_thread` 包住 httpx 同步请求，不堵事件循环；异常只记类型名，不记 URL 与正文。
- **日志只记形状**：`ok / error / 篇数 / truncated`，不把文章内容或用户原话写进日志。
- **总长二次兜底**：单篇 6000 字之外，拼起来超过 8000 字还会再截并标注。

## 自测

```bash
python -X utf8 test_readlink.py
```

离线 17 条 + 联网 4 条（example.com 连不上就跳过）。

## 已知限制

- 只解析静态 HTML 的正文（`#js_content`、`<article>`、`<body>`），SPA 或必须登录的页面会落到 `empty`，这是有意的——不装浏览器。
- 三篇上限、6000/8000 字上限写死在 `api.py` / `main.py`，改要动代码。
