<!--
Template for FOLLOW-UP pull requests to rrousselGit/riverpod, used once the
first one (zh-sync/UPSTREAM_PR.md, which explains the setup, the versioning
mechanism and AI assistance) has been merged, i.e. once upstream already has
website/i18n/zh-Hans/TERMINOLOGY.md. Keep it short: no repeated background. The checklist is
left unticked on purpose: tick it by hand only after proofreading.
-->
## docs(zh-Hans): sync Simplified Chinese translation

Brings the zh-Hans translation up to date with `rrousselGit/riverpod@{{UP}}`. Translation version: `{{H}}`.
Only `website/i18n/zh-Hans/**` is changed, plus `website/src/documents_meta.js`, regenerated with `node meta_generator.js`.

- Files: {{ADDED}} added, {{MODIFIED}} modified, {{DELETED}} deleted
- Stale zh-Hans pages in `outdatedTranslations`: {{STALE_BEFORE}} → {{STALE_AFTER}}
- `docusaurus build --locale zh-Hans` passes

### Checklist

- [ ] Every changed page was proofread by a human against the English original (drafts are AI-assisted)
- [ ] The rendered zh-Hans pages were checked in a local preview
