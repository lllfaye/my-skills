# 本地安装与运行笔记

安装于 2026-12-10，来源 `jimliu/baoyu-skills@baoyu-post-to-wechat`（仓库 ★28.3K，v1.118.2）。

**纳管方式**：`skills-manager-cli skills adopt --git-url … --git-subpath …`
→ `source_type: "git"`，skill_id `acff4805-c8fb-42f0-bdb1-cc333c1a531a`，可追踪上游更新。

## 1. 文件完整性（重要）

本机安装时 GitHub 直连不通（代理 502），改用 jsdelivr 镜像拉取，触发限流，
**`scripts/md/` 子目录未拉取完整**。影响如下：

| 模式 | 可用性 | 说明 |
| --- | --- | --- |
| `--html <path>` | ✅ 可用 | 你的主场景，直接粘贴 HTML |
| `--content` + `--image` | ✅ 可用 | 纯文本/富文本 |
| `--markdown <path>` | ❌ 不可用 | 依赖 `scripts/md/`（含 cli.ts、render.ts、主题、katex 等 20+ 文件） |

如需 markdown 模式，补该子目录并 `cd scripts/md && npm install` 即可。
`md-to-wechat.ts` 文件在，但其依赖目录缺失，单独运行会失败。

## 2. 不需要 bun，用 node 即可

SKILL.md 全部示例写 `npx -y bun xxx.ts`，但实测 Node v22.23.4 可直接执行：

```bash
node wechat-article.ts --help      # 已验证通过
node check-permissions.ts          # 已验证通过
```

依据：脚本无 `Bun.*` 专有 API，无 `enum`/`namespace`。若上游更新后出现，再 `npm install -g bun`（本机 npm 全局目录可写，无需 sudo）。

## 3. 依赖

```bash
cd scripts && npm install --omit=dev
```

166 包 / 79MB，含 `baoyu-chrome-cdp`、`baoyu-md`、`jimp`、`@jsquash/webp`、`socks`。
`node_modules/` 已在 `~/.skills-manager/skills/.gitignore` 中忽略。

## 4. 环境检查结果（2026-12-10）

| 项 | 状态 | 说明 |
| --- | --- | --- |
| Profile isolation | ✅ | `~/Library/Application Support/baoyu-skills/chrome-profile` 已创建 |
| Clipboard copy (image) | ✅ | Swift/AppKit NSPasteboard |
| Paste keystroke (osascript) | ✅ | System Events 可发按键 |
| Accessibility (System Events) | ❌ | 未授权，**不影响主路径** |
| **Chrome** | ❌ | **本机仅有 Safari，CDP 不支持 → 硬阻塞** |
| Bun runtime | ❌ | 不影响，用 node |
| API credentials | ⚠️ | 未配置，浏览器方式不需要 |

**为什么辅助功能权限不阻塞**：`wechat-article.ts` 粘贴走 CDP
`Input.dispatchKeyEvent`（196/198/214/220 行），不走 osascript；剪贴板写入走 NSPasteboard。

## 5. 使用命令

```bash
cd ~/.skills-manager/skills/baoyu-post-to-wechat/scripts
node wechat-article.ts --title "标题" --html /path/to/article.html --submit
```

- `--submit` = 保存为草稿；不加则只填充编辑器不保存
- `--cdp-port <port>` 连接已开的 Chrome 调试端口，复用现有登录态
- `--profile <dir>` / `--account <alias>` 多账号隔离
- 首次运行拉起浏览器，需扫码登录一次，之后 profile 复用

## 6. 技术要点备查

- 主路径不依赖任何浏览器 skill：`wechat-article.ts` / `wechat-browser.ts` 走自研 `scripts/cdp.ts` + `baoyu-chrome-cdp`
- 仓库中 `wechat-agent-browser.ts` 会 `spawnSync('agent-browser')`，但 SKILL.md 与 references 从未提及，属未启用实现
- API 方式的 `draft/add` 需已认证公众号 + IP 白名单；个人主体订阅号通常无权限。若本地 IP 不在白名单，可用其 `remote-api` 模式（SSH SOCKS5 仅转发 API 请求）
