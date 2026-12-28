# zh-sync：Riverpod 中文文档同步工具

本 fork（`yang-lile/riverpod`）只为一件事服务：维护 Riverpod 官网的简体中文（zh-Hans）翻译。
这个目录和 `.github/workflows/zh-*.yml` 是 fork 自己的工具，**不会**出现在给上游的分支里。

> **核心原则：不打扰上游维护者。** 所有自动流程只读上游、只在本 fork 内推分支和开 PR，
> 从不对 `rrousselGit/riverpod` 做任何写操作。发布到上游永远由人手动点击完成。

## 分支

```
rrousselGit/riverpod:master
        │  zh-sync.yml 每天 fast-forward（只读上游）
        ▼
upstream               上游镜像：永远等于上游 master，不放任何自己的提交，不要往里合并任何东西
        │  fork 内的同步 PR：upstream → master（只在上游改了 website/ 时开出；Create a merge commit 合并）
        ▼
master（默认分支）      上游 + website/i18n/zh-Hans 翻译 + zh-sync 工具 + zh-*.yml 工作流
        │  zh-upstream-pr.yml：翻译和上游有差异时自动生成
        ▼
zh-hans-upstream-<hash> 上游镜像 + 只覆盖 website/i18n/zh-Hans（+ 重新生成的 documents_meta.js）
        │  fork 内的草稿 PR：zh-hans-upstream-<hash> → upstream（只用于预览，不要合并）
        ▼
（手动）点击草稿 PR 里的比较链接 → 自己点 Create pull request → rrousselGit/riverpod
```

- 翻译和上游有什么差别：`git diff upstream master -- website/i18n/zh-Hans`
- `<hash>` 是 `master` 上最后一次改动 `website/i18n/zh-Hans` 的提交。同样的翻译内容对应同一个分支名，只会生成一次。

## 文件

| 文件 | 作用 |
| --- | --- |
| `STYLE.md` | 翻译规范：双语注释格式、import 路径、锚点、标点、术语表、术语角标 |
| `../website/i18n/zh-Hans/TERMINOLOGY.md` | 术语对照与译名理由（结合函数式编程语境），面向读者，随翻译提交上游；译文中术语首次出现处的上标“注”链接到它 |
| `zh_sync.py` | 比对英文与中文、记录同步点、术语角标、生成变更报告（只依赖 Python 3 标准库） |
| `state.json` | 每篇译文最后同步到的英文 commit；界面文案的专有名词白名单 |
| `STATUS.md` | 自动生成的全部文档翻译状态 |
| `sync_upstream.sh` | 更新 `upstream` 镜像，试合并并生成报告，创建/刷新同步 PR（`zh-sync.yml` 调用） |
| `upstream_pr.sh` | 翻译有差异时生成 `zh-hans-upstream-<hash>`，检查后开 fork 内草稿 PR（`zh-upstream-pr.yml` 调用） |
| `UPSTREAM_PR.md` | 给上游维护者的 PR 说明模板（为什么改动大、工具不随 PR 提交、后续如何维护、AI 辅助声明）；`upstream_pr.sh` 填好数字后放进草稿 PR，手动发布时复制使用 |
| `UPSTREAM_PR_UPDATE.md` | 后续 PR 的简短说明模板：上游已有 `TERMINOLOGY.md`（说明首个 PR 已合并）时自动改用它，不再重复背景、版本号机制和 AI 声明 |
| `update_upstream_pr.sh` | 上游 PR 已开出后，把 `master` 的新译文作为追加提交推到 PR 分支（只能手动运行，默认不推送） |
| `merge_upstream.sh` | 同步 PR 有冲突时，在本地合并上游（翻译保留本仓库版本） |
| `../.github/workflows/zh-sync.yml` | 每天运行 `sync_upstream.sh`，也可手动触发 |
| `../.github/workflows/zh-check.yml` | 推送或 PR 改动译文时校验：改动过的文档必须完整（含代码注释和片段副本）并构建通过 |
| `../.github/workflows/zh-upstream-pr.yml` | `zh-sync.yml` 成功后自动运行 `upstream_pr.sh`，也可手动触发 |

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
每天 zh-sync.yml
   │  upstream 镜像每天前进；上游改了 website/（且 master 还没有）时 → 同步 PR“chore(zh-sync): 同步上游 xxxx”：改动的英文文档、需要处理的中文段落、英文 diff、新增界面文案
   │  有空时：用 Create a merge commit 合并（有冲突时本地运行 zh-sync/merge_upstream.sh）
   ▼
本地翻译：show → 修改译文 → mark → 提交推送 master
   │
   ▼
zh-upstream-pr.yml（每次同步后自动运行，或在 Actions 页面手动运行）
   │  翻译和上游有差异、且这个版本还没生成过 → 检查（check、terms --check、zh-Hans 构建）
   │  → 推送 zh-hans-upstream-<hash>，开 fork 内草稿 PR“[预览，勿合并] zh-Hans 翻译 <hash>”，关闭旧的草稿 PR
   ▼
（手动）觉得可以发布了：打开草稿 PR 里的比较链接，检查后自己点 Create pull request
```

同步 PR 只追踪变更、不做翻译，可以放着不处理，镜像前进时它会自动更新。
正文除了本次区间的英文变更，还有一节“合并后仍未同步的文档（全部欠账）”：以前的同步 PR 合并后没翻完的文档会一直列在这里，
直到翻译并 `mark` 为止（`python3 zh-sync/zh_sync.py backlog` 可在本地查看）。
上游只改了 `packages/` 等与网站无关的内容时不会开同步 PR，所以 GitHub 首页的“落后 N 个提交”平时不为 0，这是正常的；
等下一次文档改动时，同步 PR 会把中间积累的上游提交一起合进来。判断翻译是否都进了上游，看 `git diff upstream master -- website/i18n/zh-Hans`，不要看领先/落后的提交数。
不要点 GitHub 首页的 **Sync fork**：有冲突时它只提供 “Discard commits”，会丢掉本 fork 的工具和翻译历史。

### 翻译 / 更新一篇文档

```bash
python3 zh-sync/zh_sync.py status            # 哪些文档需要处理（--all 包含已同步的）
python3 zh-sync/zh_sync.py show concepts2/refs   # 具体哪几行英文要翻译、哪几段中文过时、结构问题、未翻译的代码注释
python3 zh-sync/zh_sync.py snip concepts2/refs   # 为含英文注释的代码片段建立中文副本（之后翻译副本里的注释）
python3 zh-sync/zh_sync.py diff concepts2/refs   # 自上次同步以来英文的 git diff
# ……按 STYLE.md 修改译文，直到 show 不再报问题……
python3 zh-sync/zh_sync.py mark concepts2/refs   # 记录同步点 + 同步 version + 刷新术语角标
python3 zh-sync/zh_sync.py status --markdown zh-sync/STATUS.md
python3 zh-sync/zh_sync.py terms             # 只刷新术语角标（每篇首次出现处的上标“注”）
python3 zh-sync/zh_sync.py ui                # 界面文案（侧边栏、首页、页脚 JSON）是否有未翻译
```

状态含义：🆕 未翻译 / ⚠️ 需更新（内容或结构与英文不一致）/ 🔍 待确认（比对一致但英文 commit 比记录的新，
通常只是代码或格式改动，确认后 `mark`）/ ✅ 已同步 / 🗑️ 英文已删除（英文原文已被上游删除，上游不归档旧文档，对应译文应直接删除）。

本地预览：`cd website && npm start -- --locale zh-Hans`（要用 `npm start`：它会先运行 `meta_generator.js`，
直接运行 `npx docusaurus start` 会沿用 `master` 上上游版本的过时列表，已同步的页面也会显示“内容已过期”横幅）；
提交前建议 `npm run build -- --locale zh-Hans`，
可以发现 MDX 语法错误和失效链接。不要提交 `website/src/documents_meta.js` 的改动（`npm start` / `npm run build` 会重新生成它），
`master` 上保持上游版本，只在 `zh-hans-upstream-*` 分支里重新生成，否则每次同步上游都会冲突。

## 发布到上游（只能手动）

1. 打开最新的草稿 PR“[预览，勿合并] zh-Hans 翻译 <hash>”，它的 diff 就是要提交给上游的全部内容。
2. 点正文里的“GitHub 比较页面”链接，进入 `rrousselGit/riverpod` 的 Open a pull request 页面，检查后自己点 **Create pull request**。
   也可以在本地运行正文里给出的 `gh pr create` 命令。
3. 关闭这个草稿 PR（不要合并）。`zh-hans-upstream-<hash>` 分支要保留到上游 PR 合并或关闭为止，工作流不会自动删除任何分支。
4. 上游合并后，下一次同步会把这些提交带回 `master`，翻译差异归零，不会重复生成。

本地也可以先预览：`zh-sync/upstream_pr.sh` 只在本地生成分支并做检查，不推送；`SKIP_BUILD=1` 跳过构建。

## 上游 PR 已开出后追加修改（review 意见等）

上游 PR 的源分支就是本 fork 的 `zh-hans-upstream-<hash>`。往这个分支推新提交，上游 PR 会自动更新，不需要关掉重开。

1. **先改 `master`**：所有改动都在 `master` 上做（它是译文的唯一来源），照常 `check`、`terms`、提交并推送 `master`。
   不要直接在 PR 分支上改，否则下次会被 `master` 的版本覆盖。
2. **生成追加提交**：`zh-sync/update_upstream_pr.sh zh-hans-upstream-<hash>`。它会以 PR 分支为基础，换入 `master` 的最新 zh-Hans，
   改写 fork 链接，重新生成 `documents_meta.js`，构建检查后在本地提交，并列出相对 PR 当前版本的改动。默认不推送。
3. **手动推送**：确认无误后运行 `PUSH=1 zh-sync/update_upstream_pr.sh zh-hans-upstream-<hash>`。
   这一步会更新上游 PR、通知维护者，所以只能手动执行，CI 不会运行它。脚本只追加提交，不 rebase、不强推，review 评论的上下文会保留。
4. **回复 review**：在上游 PR 里简短回复每条意见（已修改，或说明为什么不改），然后 resolve。
   改的是英文原文本身就有的问题（代码示例与英文一致的地方）时，不要只改中文：译文要和英文保持一致，应另外向上游报告英文问题。

追加修改后，每日工作流仍可能为 `master` 的新版本生成一个新的 fork 内草稿 PR，它只是预览，关闭即可，不要再从它开新的上游 PR。

## 仓库设置（首次需要在 GitHub 网页上手动配置）

1. **Secret `ZH_SYNC_TOKEN`**：创建 fine-grained personal access token，Repository access 只选 `yang-lile/riverpod`，
   权限给 Contents、Pull requests、Workflows 的 Read and write。存到 Settings → Secrets and variables → Actions。
   它只能访问本 fork，从机制上保证工作流碰不到上游。
2. **默认分支**保持 `master`（定时任务和 `workflow_run` 只在默认分支上运行）。
3. Settings → General → Pull Requests：只保留 **Allow merge commits**，取消 squash 和 rebase，避免同步 PR 合并错方式。
4. Actions 页面：把上游带来的 workflow（CI、Check CHANGELOG.md 等）逐个 Disable，避免它们在 fork 上运行。

## 合并冲突

`master` 只比上游多 `website/i18n/zh-Hans`、`zh-sync/` 和 `zh-*.yml`，通常不会冲突。只有上游也改了 zh-Hans 时，
同步 PR 才会在 GitHub 上显示冲突，PR 正文会列出冲突文件。这时在本地运行 `zh-sync/merge_upstream.sh`：
翻译和工具保留本仓库版本，其余采用上游版本。检查后 `git push origin master`，同步 PR 会自动变成已合并。
