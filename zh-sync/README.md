# zh-sync：Riverpod 中文文档同步工具

本 fork（`yang-lile/riverpod`）用来维护 Riverpod 官网的简体中文（zh-Hans）翻译，并定期向上游
`rrousselGit/riverpod` 提交。这个目录里是追踪英文变更、维护翻译所需的全部工具，**不会**带进给上游的 PR。

| 文件 | 作用 |
| --- | --- |
| `STYLE.md` | 翻译规范：双语注释格式、import 路径、锚点、术语表 |
| `../website/i18n/zh-Hans/TERMINOLOGY.md` | 术语对照与译名理由（结合函数式编程语境），面向读者，随翻译提交上游；译文中术语首次出现处的上标“注”链接到它 |
| `zh_sync.py` | 比对英文与中文、记录同步点、生成变更报告（只依赖 Python 3 标准库） |
| `state.json` | 每篇译文最后同步到的英文 commit；界面文案的专有名词白名单 |
| `STATUS.md` | 自动生成的全部文档翻译状态 |
| `sync_upstream.sh` | 合并上游 → 推送 `zh-sync/upstream` 分支 → 创建/更新同步 PR |
| `prepare_upstream_pr.sh` | 生成只含 zh-Hans 翻译的干净分支，用于给上游提 PR |
| `../.github/workflows/zh-sync.yml` | 每周一自动运行 `sync_upstream.sh`，也可手动触发 |

## 为什么以英文为准

作者 Remi Rousselet 是法国人，但上游文档一直是**先写英文**，其他语言都是社区翻译：
`website/docusaurus.config.js` 的 `defaultLocale` 是 `en`；`website/docs/`（英文）有近 500 次提交，
而 `i18n/fr` 不到 80 次，3.0 新增的 concepts2 / how_to 等文档法语一篇都没有；
`website/meta_generator.js` 也是用各语言 frontmatter 的 `version` 与英文比较来显示“译文可能过时”横幅。
所以英文是唯一可信的源语言。

## 英文如何对应到中文

1. **文件一一对应**：`website/docs/<id>.mdx` ↔ `website/i18n/zh-Hans/docusaurus-plugin-content-docs/current/<id>.mdx`。
2. **段落一一对应**：译文在每段中文前用 `<!--- 英文原文 -->` 保留原文（沿用现有中文译文的格式）。
   `zh_sync.py` 逐行比对这些注释和当前英文：
   - 英文里有、注释里没有的行 → 新增或被改动的英文，需要翻译；
   - 注释里有、英文里没有的行 → 这段中文已过时，需要按新英文改写。
3. **结构对应**：代码块、import、组件标签、提示块、链接定义、标题锚点都必须与英文一致，脚本会逐项检查。
4. **版本对应**：`state.json` 记录每篇译文同步到的英文 commit，`zh_sync.py diff <id>` 可以直接看到此后英文的完整 git diff；
   `mark` 时同时把 frontmatter 的 `version` 改成和英文一致，上游网站的“过时译文”横幅就会消失。

## 日常流程

```
上游有更新
   │  每周一（或在 Actions 页面手动 Run workflow）
   ▼
zh-sync.yml → sync_upstream.sh
   │  合并上游到 zh-sync/upstream 分支，补齐新增的界面文案 key，刷新 STATUS.md
   ▼
PR“chore(zh-sync): 同步上游 xxxx”→ 列出改动的英文文档、需要处理的中文段落、英文 diff
   │  有空时：用 Create a merge commit 合并（不要 squash）
   ▼
本地翻译：show → 修改译文 → mark → 提交推送 master
   │  攒够一批后
   ▼
prepare_upstream_pr.sh → 给 rrousselGit/riverpod 提 PR
```

同步 PR 只追踪变更、不做翻译，可以放着不处理；下次运行会在同一个 PR 上累积更新。

### 翻译 / 更新一篇文档

```bash
python3 zh-sync/zh_sync.py status            # 哪些文档需要处理（--all 包含已同步的）
python3 zh-sync/zh_sync.py show concepts2/refs   # 具体哪几行英文要翻译、哪几段中文过时、结构问题
python3 zh-sync/zh_sync.py diff concepts2/refs   # 自上次同步以来英文的 git diff
# ……按 STYLE.md 修改译文，直到 show 不再报问题……
python3 zh-sync/zh_sync.py mark concepts2/refs   # 记录同步点 + 同步 version + 刷新术语角标
python3 zh-sync/zh_sync.py status --markdown zh-sync/STATUS.md
python3 zh-sync/zh_sync.py terms             # 只刷新术语角标（每篇首次出现处的上标“注”）
python3 zh-sync/zh_sync.py ui                # 界面文案（侧边栏、首页、页脚 JSON）是否有未翻译
```

状态含义：🆕 未翻译 / ⚠️ 需更新（内容或结构与英文不一致）/ 🔍 待确认（比对一致但英文 commit 比记录的新，
通常只是代码或格式改动，确认后 `mark`）/ ✅ 已同步 / 🗑️ 英文已删除（英文原文已被上游删除，上游不归档旧文档，对应译文应直接删除）。

本地预览：`cd website && yarn && yarn docusaurus start --locale zh-Hans`；提交前建议 `yarn docusaurus build --locale zh-Hans`，
可以发现 MDX 语法错误和失效链接。

### 给上游提 PR

```bash
zh-sync/prepare_upstream_pr.sh            # 基于 upstream/master 生成 zh-hans-docs-YYYYMMDD 分支
git push origin zh-hans-docs-YYYYMMDD
gh pr create -R rrousselGit/riverpod --base master --head yang-lile:zh-hans-docs-YYYYMMDD
```

该分支只包含 `website/i18n/zh-Hans` 和重新生成的 `website/src/documents_meta.js`，不含本目录和 fork 的 workflow。

## 本地手动同步

```bash
DRY_RUN=1 zh-sync/sync_upstream.sh   # 只在本地生成 zh-sync/upstream 分支并打印 PR 正文
zh-sync/sync_upstream.sh             # 推送分支并创建/更新 PR（需要 gh 已登录）
```

## 仓库设置（首次需要手动配置）

- Settings → Actions → General → Workflow permissions：Read and write，并勾选 *Allow GitHub Actions to create and approve pull requests*。
- 上游改动 `.github/workflows/*` 时，默认 `GITHUB_TOKEN` 无权推送，workflow 会失败并提示。此时在本地运行
  `zh-sync/sync_upstream.sh`，或在 Secrets 里配置带 `repo` + `workflow` 权限的 `ZH_SYNC_TOKEN`。
- 建议在 fork 上停用上游自带的 CI 等 workflow（Actions 页面 → 选中 workflow → Disable，或 `gh workflow disable`），避免同步 PR 触发整套 Flutter 测试。
- 合并冲突的自动处理：`website/i18n/zh-Hans`、`zh-sync/` 和本 workflow 保留 fork 的版本，其余文件采用上游版本，PR 正文会列出这些文件。
