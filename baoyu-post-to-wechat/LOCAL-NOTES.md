# 本地改动记录（baoyu-post-to-wechat）

本机没有装 Google Chrome，也没有装 Bun。为了让这个技能跑起来做了以下处理。
**技能 update 后这些改动会被覆盖，需要重新施加。**

## 1. Chrome 用 Chrome for Testing，靠环境变量指路

上游 `scripts/cdp.ts` 的候选路径里只有 `/Applications/Google Chrome.app` 等五个，
不包含 `~/Applications`，也不包含 `Google Chrome for Testing.app`。所以只能走环境变量：

```bash
export WECHAT_BROWSER_CHROME_PATH="/Users/ljl/.agent-browser/browsers/chrome-160.0.8195.19/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
```

注意：这个 Chrome for Testing 是给 agent-browser 用的同一份，在
`~/.agent-browser/browsers/chrome-160.0.8195.19/` 下。如果要换版本，
路径里的版本号要跟着改。

## 2. 不用 bun，直接用 node 跑

SKILL.md 里所有命令都写成 `${BUN_X}`（默认 `bun`，回退 `npx -y bun`），
但脚本本身没有用任何 Bun 专有 API。Node v22.23.4 原生支持直接执行 `.ts`，
所以本机一律把 `${BUN_X}` 替换成 `node`：

```bash
cd ~/.skills-manager/skills/baoyu-post-to-wechat/scripts
node wechat-article.ts --title "标题" --html /path/to/article.html --submit
```

`check-permissions.ts` 会报 "Bun runtime: Cannot run bun"，属于误报，忽略即可。

## 3. 依赖已装好

`scripts/node_modules` 用 npm 装过（5 个直接依赖，含 @jsquash/webp / baoyu-chrome-cdp /
baoyu-md / jimp / socks）。`node_modules/` 已加入 `~/.skills-manager/skills/.gitignore`，
不会被当成技能内容同步。

## 4. 还没有的凭证

- API 方式（`--api`，即 `wechat-api.ts`）需要 AppID + AppSecret，且本机出口 IP
  要在公众号的 IP 白名单里。个人订阅号一般没有 `draft/add` 接口权限。
- 浏览器方式不需要凭证，但首次运行要扫码登录，登录态存在
  `~/Library/Application Support/baoyu-skills/chrome-profile`。

## 5. 上游版本

2026-12-10 从 `codeload.github.com` 拉的 tarball（jsdelivr 逐文件拉太慢且会限流）。
那一刻的 `skills/baoyu-post-to-wechat` 已经是个重构版：**`scripts/md/` 子目录
已不存在**，Markdown → HTML 的渲染拆到了独立技能 `baoyu-markdown-to-html`，
本技能只保留 `md-to-wechat.ts` 薄封装。所以 `--md` / `--markdown` 模式依赖
`baoyu-md` npm 包（已装），不依赖那个子目录。
