#!/usr/bin/env bash
# Daily upstream tracking (run by .github/workflows/zh-sync.yml, or locally).
#
#   1. Fast-forward the fork's mirror branch `upstream` to rrousselGit/riverpod:master.
#   2. Only website/ matters for the translation: if upstream changed nothing
#      there that master lacks, stop (the mirror is still fast-forwarded).
#      Otherwise, if master does not contain it yet, trial-merge upstream into master in a
#      throw-away worktree and build a report: which English docs changed, which
#      zh-Hans paragraphs must follow, new UI strings, conflicts, plus the full
#      backlog (every doc still out of sync after the merge, from any earlier sync).
#   3. Create or refresh the fork-internal PR `upstream` → `master` with that
#      report. Merge it with "Create a merge commit". Nothing is translated here.
#
#   zh-sync/sync_upstream.sh            # needs git, python3, gh (logged in)
#   DRY_RUN=1 zh-sync/sync_upstream.sh  # print the report, push nothing
#
# Environment: UPSTREAM_URL, UPSTREAM_BRANCH (master), BASE_BRANCH (master),
#   MIRROR_BRANCH (upstream), REPO (owner/name, default: from origin), DRY_RUN.

set -euo pipefail

UPSTREAM_URL="${UPSTREAM_URL:-https://github.com/rrousselGit/riverpod.git}"
UPSTREAM_BRANCH="${UPSTREAM_BRANCH:-master}"
BASE_BRANCH="${BASE_BRANCH:-master}"
MIRROR_BRANCH="${MIRROR_BRANCH:-upstream}"
DRY_RUN="${DRY_RUN:-0}"

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
REPO="${REPO:-$(git remote get-url origin | sed -E 's#(git@github.com:|https://github.com/)##; s#\.git$##')}"

git remote get-url upstream >/dev/null 2>&1 || git remote add upstream "$UPSTREAM_URL"
git fetch --quiet upstream "$UPSTREAM_BRANCH"
git fetch --quiet origin "$BASE_BRANCH"

up="$(git rev-parse "upstream/${UPSTREAM_BRANCH}")"
base="$(git rev-parse "origin/${BASE_BRANCH}")"

# 1. mirror branch: fast-forward only (a non-fast-forward push is rejected)
if [ "$DRY_RUN" = 1 ]; then
  echo "DRY_RUN：跳过推送镜像分支 ${MIRROR_BRANCH} → ${up:0:9}"
else
  git push --quiet origin "${up}:refs/heads/${MIRROR_BRANCH}"
  echo "镜像分支 ${MIRROR_BRANCH} → ${up:0:9}"
fi

if git merge-base --is-ancestor "$up" "$base"; then
  echo "origin/${BASE_BRANCH} 已包含上游 ${up:0:9}，无需同步。"
  exit 0
fi
prev="$(git merge-base "$base" "$up")"

# Only website/ matters. Compare contents, not commits: when upstream
# squash-merges our translation PR, its zh-Hans becomes what master already has,
# so that does not count; zh-Hans edits by someone else upstream do.
if git diff --quiet "$base" "$up" -- website ':(exclude)website/i18n/zh-Hans' \
  && { git diff --quiet "$prev" "$up" -- website/i18n/zh-Hans \
       || git diff --quiet "$base" "$up" -- website/i18n/zh-Hans; }; then
  echo "上游 ${prev:0:9} → ${up:0:9} 没有 ${BASE_BRANCH} 缺少的 website/ 改动，不开同步 PR。"
  exit 0
fi
echo "上游 ${prev:0:9} → ${up:0:9}，生成同步报告"

# 2. trial merge in a temporary worktree (never pushed)
wt="$(mktemp -d)"
body="$(mktemp)"
cleanup() { git worktree remove --force "$wt" >/dev/null 2>&1 || rm -rf "$wt"; git worktree prune; }
trap cleanup EXIT
git worktree add --quiet --detach "$wt" "$base"
[ -d website/node_modules ] && ln -s "$ROOT/website/node_modules" "$wt/website/node_modules"

conflicts=""
(
  cd "$wt"
  git -c user.name=zh-sync -c user.email=zh-sync@localhost merge --no-ff --no-edit "$up" >/dev/null 2>&1 || {
    while IFS= read -r f; do
      [ -z "$f" ] && continue
      echo "$f" >> "$wt/.zh-conflicts"
      case "$f" in
        website/i18n/zh-Hans/*|zh-sync/*|.github/workflows/zh-*) side=2 ;;
        *) side=3 ;;
      esac
      if git cat-file -e ":$side:$f" 2>/dev/null; then git checkout "--$([ $side = 2 ] && echo ours || echo theirs)" -- "$f"; git add -- "$f"; else git rm --quiet -- "$f"; fi
    done < <(git diff --name-only --diff-filter=U)
    git -c user.name=zh-sync -c user.email=zh-sync@localhost commit --quiet --no-edit
  }
)
[ -f "$wt/.zh-conflicts" ] && conflicts="$(cat "$wt/.zh-conflicts")"

new_ui=""
if [ -d "$wt/website/node_modules" ]; then
  snap="$(mktemp -d)"
  cp "$wt"/website/i18n/zh-Hans/*.json "$snap/" 2>/dev/null || true
  cp -R "$wt/website/i18n/zh-Hans/docusaurus-plugin-content-docs/current.json" "$snap/docs-current.json" 2>/dev/null || true
  (cd "$wt/website" && npx --no-install docusaurus write-translations --locale zh-Hans >/dev/null 2>&1) || true
  new_ui="$(python3 - "$snap" "$wt/website/i18n/zh-Hans" <<'PY'
import json, sys, pathlib
snap, cur = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
pairs = [(p, snap / p.name) for p in cur.glob("*.json")]
pairs.append((cur / "docusaurus-plugin-content-docs/current.json", snap / "docs-current.json"))
for now, old in pairs:
    if not now.exists():
        continue
    a = json.loads(old.read_text()) if old.exists() else {}
    for k, v in json.loads(now.read_text()).items():
        if k not in a:
            print(f"- `{k}`：{v.get('message', '')}")
PY
)"
  rm -rf "$snap"
fi

{
  echo "自动同步上游 \`rrousselGit/riverpod@${up:0:9}\`（本 PR 的源分支 \`${MIRROR_BRANCH}\` 是上游的镜像，每天自动更新）。"
  echo
  echo "- 合并时请使用 **Create a merge commit**，不要 squash / rebase。"
  echo "- 合并后按需翻译：\`python3 zh-sync/zh_sync.py show <文档 id>\` 查看需要改的段落，改完 \`mark\`。完整流程见 \`zh-sync/README.md\`。"
  echo
  if [ -n "$conflicts" ]; then
    echo "### ⚠️ 合并冲突：GitHub 上无法直接合并"
    echo
    echo "请在本地运行 \`zh-sync/merge_upstream.sh\`（翻译和 zh-sync 保留本仓库版本，其余采用上游版本），检查后推送 master，本 PR 会自动变为已合并。冲突文件："
    echo
    echo "$conflicts" | sed 's/^/- `/; s/$/`/'
    echo
  fi
  (cd "$wt" && python3 zh-sync/zh_sync.py report --from "$prev" --to HEAD --max-chars 50000)
  echo
  # Not only this range: whatever is still out of sync after the merge, so that
  # work left over from an earlier sync PR keeps being listed until it is done.
  (cd "$wt" && python3 zh-sync/zh_sync.py backlog)
  echo
  echo "### 界面文案"
  echo
  if [ -n "$new_ui" ]; then
    echo "上游新增了以下界面文案 key。合并后在本地运行 \`cd website && npx docusaurus write-translations --locale zh-Hans\`，再翻译："
    echo
    echo "$new_ui" | head -50
  else
    (cd "$wt" && python3 zh-sync/zh_sync.py ui)
  fi
} > "$body"

if [ "$DRY_RUN" = 1 ]; then
  echo "DRY_RUN：PR 正文如下"
  cat "$body"
  exit 0
fi

# 3. fork-internal PR: upstream → master
title="chore(zh-sync): 同步上游 ${up:0:9}"
pr="$(gh pr list -R "$REPO" --head "$MIRROR_BRANCH" --base "$BASE_BRANCH" --state open --json number -q '.[0].number')"
if [ -n "$pr" ]; then
  gh pr edit "$pr" -R "$REPO" --title "$title" --body-file "$body" >/dev/null
  echo "已更新 PR #$pr"
else
  gh pr create -R "$REPO" --base "$BASE_BRANCH" --head "$MIRROR_BRANCH" --title "$title" --body-file "$body"
fi
