<!--
Template for the description of a pull request to rrousselGit/riverpod.
upstream_pr.sh fills in the {{…}} placeholders and shows the result in the
fork-internal draft PR, ready to copy. Nothing is sent upstream automatically.
The checklist is left unticked on purpose: tick it by hand only after proofreading.
-->
## docs(zh-Hans): update the Simplified Chinese translation

This PR updates the zh-Hans translation of the website to the current English docs (Riverpod 3.0).
**It only touches `website/i18n/zh-Hans/**`**, plus `website/src/documents_meta.js`, regenerated with `node meta_generator.js`.
No English docs, code, packages or CI files are changed.

- Based on `rrousselGit/riverpod@{{UP}}`, translation version `{{H}}` from [{{FORK}}](https://github.com/{{FORK}})
- Files: {{ADDED}} added, {{MODIFIED}} modified, {{DELETED}} deleted
- Checked: `docusaurus build --locale zh-Hans` passes (MDX syntax, broken links)
- Stale zh-Hans pages in `outdatedTranslations` (`documents_meta.js`): **{{STALE_BEFORE}} → {{STALE_AFTER}}**

### Why the diff is large

1. **Obsolete pages removed.** Most deletions are old translations of pages that no longer exist in `website/docs`, for example `essentials/*`, `providers/*`, `concepts/reading` and `cookbooks/*`.
   Docusaurus already ignores them, so they were dead files. Their code samples are removed with them.
2. **Docs retranslated against the current English.** All {{DOCS}} translated pages now follow the 3.0 docs paragraph by paragraph. That includes concepts2, how_to, migration and whats_new.
   Each Chinese paragraph keeps the English original above it in a `<!--- … -->` comment, which makes review and future syncs mechanical.
   Pages that are not translated yet fall back to English as usual.
3. **Code snippet copies ({{SNIPPETS}} files: `.dart` / `index.ts(x)`).** Some pages import code samples whose comments are English prose.
   To show those comments in Chinese, the zh page imports a local copy next to it, where **only the comments are translated**.
   A check enforces that the code is identical to the English file once comments are stripped.
   `website/analysis_options.yaml` and `build.yaml` already exclude `i18n/**`, so these copies are not analyzed or built as Dart.
   If upstream changes a sample, the fork's tooling flags the copy as outdated.
4. **`TERMINOLOGY.md` (new).** This is a reader-facing glossary explaining the Chinese names chosen for provider, notifier, dispose, mutation and similar terms.
   The first occurrence of such a term on a page has a small superscript link to it.

### Follows the page versioning mechanism

As described in #4836, every translated page carries the same frontmatter `version` as its English page.
`documents_meta.js` is regenerated with the repository's own `meta_generator.js`, not edited by hand.
After merging, no zh-Hans page shows the "outdated translation" banner.
The fork's tooling uses the same mechanism: a page whose `version` is lower than the English one is treated as needing an update.
Its extra paragraph-level comparison against the English text is used only inside the fork and adds nothing to this repository.

This PR can be judged without reading Chinese: it only touches the zh-Hans directory, the zh-Hans site builds, and the stale list is cleared.

### What is *not* included

The fork keeps its own tooling for tracking upstream: `zh-sync/` and `.github/workflows/zh-*.yml`.
It lives only on the fork's `master` and is deliberately **not** part of this PR.
The branch proposed here is built as upstream `master` with only the zh-Hans directory replaced.

### How the translation is maintained from now on

All of this runs inside the fork and only **reads** this repository:

- **Daily:** a mirror branch fast-forwards to `rrousselGit/riverpod:master`.
  A fork-internal PR then lists which English docs changed and which Chinese paragraphs must follow.
- **On every translation change:** CI checks that each changed page is complete, has the same structure as the English page, has translated code comments, and builds.
- **When the translation differs from upstream:** a preview branch and a draft PR are created **inside the fork**.
- **Publishing:** sending a PR here is always a **manual** step by a human.
  Nothing in the automation opens PRs, issues or comments on this repository, and updates will be batched rather than frequent.

### On AI assistance

The translation was drafted with AI assistance (Claude). It was then proofread and corrected by a human maintainer of the fork.
In addition, an independent AI review pass compared every page with the English original and flagged unclear or mistranslated passages.
Pages that read like machine translation were retranslated from scratch rather than patched sentence by sentence.
Term choices and the style guide are written down, so the translation stays consistent as it is updated.
The goal is to balance translation quality against the cost of keeping up with the English docs.
Feedback from Chinese readers is welcome; issues about the translation can be filed in [{{FORK}}](https://github.com/{{FORK}}/issues) to avoid noise here.

### Checklist

- [ ] Every changed page was proofread by a human against the English original (drafts are AI-assisted)
- [ ] The rendered zh-Hans pages were checked in a local preview

---

<details><summary>中文说明</summary>

本 PR 把官网简体中文翻译更新到当前英文文档（Riverpod 3.0）。**只改动 `website/i18n/zh-Hans/**`**，外加用 `meta_generator.js` 重新生成的 `website/src/documents_meta.js`，不涉及英文文档、代码和 CI。

**改动大的原因：**
1. 删除了英文已不存在页面的旧译文。Docusaurus 本来就不会显示它们。
2. 按 3.0 英文逐段重译。每段中文上方用 `<!--- -->` 保留英文原文，方便审阅和后续同步。
3. 新增代码片段副本，只翻译注释，代码与英文版一致，由检查脚本保证。`i18n/**` 已被 analyzer 和 build 排除。
4. 新增面向读者的 `TERMINOLOGY.md`，说明术语译名的由来。

**遵守版本号机制**（见 #4836）：每篇译文的 frontmatter `version` 都和英文一致，`documents_meta.js` 用仓库自带的 `meta_generator.js` 生成。合并后 zh-Hans 的过时页面从 {{STALE_BEFORE}} 篇变为 {{STALE_AFTER}} 篇。维护者不读中文也能判断：只动 zh-Hans 目录，构建通过，过时列表清零。

**不包含**：fork 自己的同步工具 `zh-sync/` 和 `zh-*.yml` 工作流，它们只在 fork 内运行。

**后续维护**：fork 每天自动跟踪上游，列出需要跟进的段落；每次改动译文时 CI 都会校验。向本仓库提交 PR 永远由人手动完成，并且会攒成一批再提，不会频繁打扰。

**AI 辅助声明**（见上方 Checklist，提交前人工勾选）：初稿借助 AI（Claude）翻译，经 fork 维护者人工校对修改。另有一轮独立的 AI 对照英文复审，读起来像机翻的文档已经整篇重译。术语和翻译规范都有文档记录，目的是在翻译质量和自动化维护成本之间取得平衡。中文读者的反馈请提到 fork 的 issue 区。

</details>
