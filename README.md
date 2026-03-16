# 微信公众号采集整理工具

一个面向微信公众号文章的轻量采集项目，包含单篇文章抓取、批量调度抓取、后台链接提取和历史文章列表导出模板。

项目目标是把一组微信文章链接尽量稳定地保存为本地可阅读、可归档的内容文件，并同时生成：

- Markdown 版本
- HTML 版本
- 本地图片资源

## 功能概览

- 单篇文章抓取：输入一篇微信文章链接，提取标题、作者、正文、图片。
- 正文去重：修复嵌套 `section/div` 导致段落重复采集的问题。
- 双格式输出：每篇文章同时保存为 `.md` 和 `.html`。
- 图片下载：自动下载正文中使用到的图片并重命名落盘。
- 批量处理：按来源文件批量抓取，支持断点续跑。
- 实时进度条：批处理时显示百分比、成功数、失败数、跳过数、速度和 ETA。
- 链接提取辅助：可在微信公众号后台页面拦截接口响应并提取文章链接。
- 后台导出模板：提供脱敏后的微信公众号后台历史文章导出脚本模板。

## 适用场景

- 归档某个公众号的历史文章
- 将微信文章保存为本地知识库素材
- 后续做文本分析、内容整理、静态展示
- 手头已有一批文章链接，需要稳定批量下载

## 项目结构

```text
.
├── README.md
├── wechat_collector.py
├── batch_processor.py
├── url_getter.js
└── urlcollector_template.py
```

## 文件说明

### `wechat_collector.py`

单篇采集主程序。

主要职责：

- 请求微信文章页面
- 解析标题、作者、发布时间、正文和图片
- 去除由于 HTML 嵌套带来的重复段落
- 下载图片到本地
- 生成 Markdown 和 HTML 文件
- 输出 JSON 摘要信息

### `batch_processor.py`

批量调度脚本。

主要职责：

- 从 CSV 或 Markdown 中读取微信文章链接
- 去重并顺序调用 `wechat_collector.py`
- 将成功链接记录到 `success.log`
- 将失败信息记录到 `error.log`
- 支持重启后自动跳过已完成链接
- 在终端显示实时进度条

### `url_getter.js`

浏览器端辅助脚本。

主要职责：

- 在微信公众号后台页面中拦截 XHR / Fetch 请求
- 读取文章列表接口响应
- 提取文章标题、日期和链接
- 辅助生成批量抓取用的链接清单

### `urlcollector_template.py`

微信公众号后台导出模板。

主要职责：

- 使用公众号后台接口拉取历史文章列表
- 导出为 CSV
- 已脱敏，需自行填入 `TOKEN`、`FAKEID` 和 Cookies

## 环境要求

- Python 3.8+
- `pip`
- 可访问微信公众号页面的网络环境

推荐可选项：

- `scrapling`
  用于增强反爬抓取；若未安装，脚本会自动回退到普通 `requests` 模式

## 安装依赖

最小依赖：

```bash
pip install requests beautifulsoup4 lxml
```

可选增强依赖：

```bash
pip install scrapling
```

## 快速开始

### 1. 抓取单篇文章

```bash
python wechat_collector.py "https://mp.weixin.qq.com/s/你的文章链接"
```

默认行为：

- 自动下载正文图片
- 同时生成 Markdown 和 HTML
- 输出抓取结果摘要

### 2. 指定输出目录

```bash
python wechat_collector.py "https://mp.weixin.qq.com/s/你的文章链接" -o ./output
```

### 3. 仅输出 JSON，不保存文件

```bash
python wechat_collector.py "https://mp.weixin.qq.com/s/你的文章链接" --json-only
```

### 4. 不下载图片

```bash
python wechat_collector.py "https://mp.weixin.qq.com/s/你的文章链接" --no-images
```

### 5. 使用增强模式

```bash
python wechat_collector.py "https://mp.weixin.qq.com/s/你的文章链接" --mode enhanced
```

## 单篇抓取参数

`wechat_collector.py` 支持以下参数：

| 参数 | 说明 |
| --- | --- |
| `url` | 目标微信文章链接，必填 |
| `--output`, `-o` | 输出目录，默认当前目录 |
| `--mode` | `light` 或 `enhanced` |
| `--format` | `json` / `markdown` / `both`，控制是否额外打印 JSON 摘要 |
| `--no-images` | 不下载图片 |
| `--json-only` | 只输出 JSON，不保存 Markdown / HTML 文件 |

说明：

- 当前版本在保存文件时始终同时生成 Markdown 和 HTML。
- `--format markdown` 不会禁用 HTML 文件保存，它只影响控制台 JSON 输出行为。

## 输出目录结构

单篇抓取后，默认输出结构类似：

```text
wechat_articles/
└── 公众号名称/
    ├── 文章标题-抓取时间.md
    ├── 文章标题-抓取时间.html
    └── images/
        ├── 文章前缀_时间戳_001.jpg
        ├── 文章前缀_时间戳_002.jpg
        └── ...
```

## 批量抓取

### 批量抓取示例

```bash
python batch_processor.py articles.csv
```

或者从 Markdown 中提取链接：

```bash
python batch_processor.py wcurl.md
```

### 支持的来源格式

- CSV：默认读取第二列作为目标 URL
- Markdown / 文本：用正则提取 `https://mp.weixin.qq.com/s/...`

### 批处理参数

| 参数 | 说明 |
| --- | --- |
| `sources` | 来源文件路径，可传多个 |
| `--min-sleep` | 每篇之间的最短休眠秒数 |
| `--max-sleep` | 每篇之间的最长休眠秒数 |
| `--short-pause-every` | 每成功多少篇触发一次短休眠 |
| `--short-pause-seconds` | 短休眠时长 |
| `--long-pause-every` | 每成功多少篇触发一次长休眠 |
| `--long-pause-seconds` | 长休眠时长 |

### 断点续跑

批处理依赖 `success.log` 记录已完成链接。

也就是说：

- 可以中途暂停
- 可以重新运行同一条命令
- 已成功的链接会自动跳过

这是当前项目的低风险恢复方式。

### 进度条显示内容

批处理运行时，终端进度条会显示：

- 总体百分比
- 已处理 / 总数
- 成功数 `S`
- 失败数 `F`
- 跳过数 `K`
- 当前速度
- 预计剩余时间 `ETA`
- 当前状态，例如抓取中、跳过、休眠倒计时

## 如何准备批量链接

### 方案一：已有 CSV

准备一个 CSV，确保第二列是文章链接，例如：

```csv
标题,链接,发布日期
示例文章,https://mp.weixin.qq.com/s/xxxx,2026-03-16
```

然后执行：

```bash
python batch_processor.py your_links.csv
```

### 方案二：使用 `url_getter.js`

适用于你已经登录微信公众号后台的情况。

大致步骤：

1. 打开公众号后台文章列表页面
2. 在浏览器开发者工具 Console 中粘贴 `url_getter.js`
3. 让脚本自动翻页并收集数据
4. 将提取结果整理为 CSV 或 Markdown
5. 用 `batch_processor.py` 批量下载

### 方案三：使用 `urlcollector_template.py`

适用于你明确知道公众号后台接口参数，并且有自己的登录态。

使用前需要自行填写：

- `TOKEN`
- `FAKEID`
- Cookies

注意：这部分涉及账号登录态，不应把真实凭证上传到公开仓库。

## 风险与限制

### 1. 微信页面结构可能变化

如果微信文章 DOM 结构变化，解析规则可能失效，需要更新选择器或遍历逻辑。

### 2. 批量抓取存在风控风险

即使当前脚本已加入随机休眠和阶段性暂停，仍然不能保证完全规避微信侧限流或封禁。

建议：

- 保持较保守的休眠参数
- 避免并发过高
- 不要短时间内重复抓取同一批链接

### 3. `scrapling` 不是必需项

如果环境里没有安装 `scrapling`，脚本会自动回退到普通抓取模式。  
这不会阻止程序运行，但某些文章的成功率可能下降。

### 4. 默认不会附带示例数据

这个仓库默认不包含采集得到的文章数据、日志、PDF 和下载后的图片资源。

## 常见问题

### Q1：为什么没有生成 HTML？

正常情况下会同时生成 `.md` 和 `.html`。  
如果没有生成，请先确认是否使用了 `--json-only`。

### Q2：为什么文章正文会重复？

当前版本已经修复常见的嵌套容器重复问题。  
如果仍有重复，大概率是原始微信页面本身存在重复展示块，需要针对具体页面结构继续调整。

### Q3：为什么批处理启动后立刻跳过很多链接？

这是因为这些链接已经存在于 `success.log` 中，属于断点续跑时的正常行为。

### Q4：为什么 ETA 看起来不准？

如果前期跳过了大量已完成链接，瞬时速度会虚高，ETA 会偏乐观。  
进入连续新抓取阶段后，ETA 会逐步稳定。

## 开发建议

如果要继续扩展这个项目，优先建议做这些事情：

- 增加 `.gitignore`
- 给批处理增加显式检查点文件
- 给 HTML 输出补充更完整的模板主题
- 为 CSV 输入增加列名自动识别
- 增加最小化测试样例

## 安全说明

请不要把以下内容提交到公开仓库：

- 微信公众号后台 Cookies
- `TOKEN`、`FAKEID`
- 运行日志
- 已下载的文章正文和图片

## License

当前仓库未附带单独 License 文件。  
如果你打算长期公开维护，建议补充一个明确的开源许可证，例如 MIT。
