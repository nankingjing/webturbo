# WebTurbo

**让任意网页极速起飞 —— 零依赖、跨平台的 AI Agent 网页性能优化与提速验收引擎**  
*专攻网页极致提速：实测真实 Core Web Vitals（LCP / INP / CLS / TTFB / TBT）与冷/暖缓存体积 · 按最大瓶颈靶向优化 · 一键生成 PR 级 Before/After 提速对比与离线可视化报告 · 纯 Python 直连本机 Chrome / Edge*

[![Zero Dependencies](https://img.shields.io/badge/Deps-0%20pip%20%7C%200%20npm-009E73.svg)](#为什么选择-webturbo)
[![OS: Linux | macOS | Windows](https://img.shields.io/badge/OS-Linux%20%7C%20macOS%20%7C%20Windows-0072B2.svg)](#跨平台与全生态兼容)
[![Agent Skills Standard](https://img.shields.io/badge/Standard-agentskills.io-1B365D.svg)](#快速安装)
[![License: MIT](https://img.shields.io/badge/License-MIT-475569.svg)](LICENSE)

[English](README.md) | 简体中文

---

## 为什么选择 WebTurbo？

市面上大多数性能优化 Skill 只是静态文档，或者强依赖 Node.js + Lighthouse + 下载 350 MB Playwright 浏览器。

**WebTurbo 将顶级的“先测后改”方法论与 100% Python 标准库实现的 Chrome DevTools Protocol（CDP）引擎打包在一起**，直接调用你电脑上已有的 Chrome、Edge、Chromium 或 Brave，**无需任何 `pip install` 或 `npm install`**：

- **零外部依赖直连 CDP**：原生 RFC 6455 WebSocket 实现，Windows / macOS / Linux 自动探测系统 Chrome 与 Edge（可选 `--engine playwright` 回退）。
- **多轮中位数去噪（`--runs 3`）**：自动统计中位数（p50）与波动区间，消除实验室单次抖动导致的 CI 误报。
- **冷缓存 + 暖缓存双测（`--warm`）**：同轮校验首次冷加载与二次命中 `Cache-Control: immutable` 后的体积与耗时变化。
- **真实交互 INP 探测（`--interact "#btn"`）**：通过真实 CDP 鼠标事件触发交互并读取 Event Timing API，绝不拿 TBT 冒充 INP。
- **内置 Before / After 自动回归对比（`--compare`）**：一键生成可直接贴进 GitHub PR 评论的 `perf-diff.md`，并支持 `--max-regression-pct` 性能退化门禁。
- **零 CDN 离线交互式 HTML 报告（`perf-report.html`）**：支持深浅色切换、Core Web Vitals 仪表盘、优化前后对比进度条、LCP 元素定位与重资源 Top 榜。

---

## 效果预览（由 WebTurbo 实测实时生成）

![WebTurbo 离线交互式性能报告 — 浅色主题](assets/demo_report_light.png)

![WebTurbo 离线交互式性能报告 — 深色主题](assets/demo_report_dark.png)

---

## 快速安装

### 方式一：通过 Agent Skills 开放标准一键安装

```bash
npx skills add nankingjing/webturbo
```

### 方式二：跨平台 Python 安装器（Windows / macOS / Linux）

```bash
git clone https://github.com/nankingjing/webturbo.git
cd webturbo

# 零依赖体检：自动检测本机 Chrome/Edge 与已安装的 AI Agent 目录
python scripts/doctor.py

# 一键安装到本机已检测到的全部 Agent（Antigravity / Claude Code / Codex / Cursor / Gemini CLI / OpenCode）
python scripts/install.py --agent auto

# 或安装到当前项目目录：
python scripts/install.py --target ./.claude/skills
```

---

## 30 秒快速上手

```bash
# 1. 采集优化前基线（移动 4x CPU + Slow 4G & 桌面双端 + 冷/暖缓存 + 真实交互 INP）
python skills/webturbo/scripts/perf_audit.py \
  --base-url http://127.0.0.1:4173 \
  --routes / /dashboard \
  --runs 3 --warm \
  --interact "button#filter-btn" \
  --budget skills/webturbo/templates/perf-budget.json \
  --out perf-before

# 2. 按实测瓶颈完成优化后，同参数复测并生成 Before/After 回归对比：
python skills/webturbo/scripts/perf_audit.py \
  --base-url http://127.0.0.1:4173 \
  --routes / /dashboard \
  --runs 3 --warm \
  --interact "button#filter-btn" \
  --budget skills/webturbo/templates/perf-budget.json \
  --compare perf-before/perf-report.json \
  --max-regression-pct 10 \
  --out perf-after

# 3. 浏览器打开 perf-after/perf-report.html 查看离线可视化报告
#    或将 perf-after/perf-diff.md 直接贴入 GitHub PR！

# 4. 运行内置实机 Chrome/Edge 自测套件：
python tests/run_all_tests.py
```

---

## 跨平台与全生态兼容

- **Windows 10/11**：自动识别 `Program Files` / `LOCALAPPDATA` 下的 Chrome 与 Microsoft Edge；强制 UTF-8 控制台安全输出；默认复制模式安装无需符号链接权限。
- **macOS**：自动识别 `/Applications/` 下的 Chrome、Edge、Chromium、Brave。
- **Linux & 无头 CI**：自动识别 `google-chrome` / `chromium` / `microsoft-edge`，自动附带容器兼容参数并绕过本机代理防止劫持 `127.0.0.1` CDP 端口。
- **全 Agent 生态**：严格遵循 `agentskills.io` 开放规范，零锁定单一平台。

---

## 开源协议

基于 [MIT License](LICENSE) 开源。
