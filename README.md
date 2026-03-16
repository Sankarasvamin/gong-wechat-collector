# 微信公众号采集整理工具

这个目录用于整理 `gong` 中适合公开上传到 GitHub 的文件，保留“单篇采集、批量处理、链接提取”这几类功能，同时排除日志、PDF、已下载文章、样例数据和敏感凭证。

## 文件说明

- `wechat_collector.py`：抓取单篇微信公众号文章，输出 Markdown 和 HTML，并下载正文图片。
- `batch_processor.py`：按 CSV 或 Markdown 中的链接批量调用采集器，支持断点续跑和实时进度条。
- `url_getter.js`：在微信公众号后台页面中拦截接口响应，提取文章标题、日期和链接。
- `urlcollector_template.py`：历史文章链接导出脚本的脱敏模板，需自行填入 `TOKEN`、`FAKEID` 和 Cookies 后使用。
## 未纳入上传目录的文件

- `urlcollector.py`：原文件包含敏感的登录态信息，不适合直接公开。
- `1-106.csv`、`107-222.csv`、`223-366.csv`：属于采集数据，不随代码目录公开上传。
- `wcurl.md`：仅包含原始链接清单，信息冗余且不利于公开整理。
- `*.log`、`*.pdf`、`wechat_articles/`：属于运行产物或下载内容，不纳入公开仓库。
