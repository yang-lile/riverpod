#!/usr/bin/env bash
# Merge the latest upstream (rrousselGit/riverpod) into a rolling branch of
# this fork and open — or refresh — a pull request that lists which English
# docs changed and where the zh-Hans translation must follow.
#
# Runs in GitHub Actions (.github/workflows/zh-sync.yml) and locally:
#   zh-sync/sync_upstream.sh            # needs git, python3, gh (logged in)
#   DRY_RUN=1 zh-sync/sync_upstream.sh  # build the branch + report, push nothing
#
# Environment:
#   UPSTREAM_URL     default https://github.com/rrousselGit/riverpod.git
#   UPSTREAM_BRANCH  default master
#   BASE_BRANCH      default master          (branch of this fork the PR targets)
#   SYNC_BRANCH      default zh-sync/upstream (rolling branch, force-pushed)
#   REPO             default: owner/name parsed from the origin remote
#   WRITE_TRANSLATIONS=1  also run `docusaurus write-translations` (needs website deps)
#   DRY_RUN=1        do not push or touch pull requests

set -euo pipefail

UPSTREAM_URL="${UPSTREAM_URL:-https://github.com/rrousselGit/riverpod.git}"
UPSTREAM_BRANCH="${UPSTREAM_BRANCH:-master}"
BASE_BRANCH="${BASE_BRANCH:-master}"
SYNC_BRANCH="${SYNC_BRANCH:-zh-sync/upstream}"
DRY_RUN="${DRY_RUN:-0}"
WRITE_TRANSLATIONS="${WRITE_TRANSLATIONS:-0}"

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"

if [ -z "${REPO:-}" ]; then
  REPO="$(git remote get-url origin | sed -E 's#(git@github.com:|https://github.com/)##; s#\.git$##')"
fi

if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "工作区有未提交的改动，请先提交或 stash。" >&2
  exit 1
fi

git remote get-url upstream >/dev/null 2>&1 || git remote add upstream "$UPSTREAM_URL"
git fetch --quiet upstream "$UPSTREAM_BRANCH"
git fetch --quiet origin "$BASE_BRANCH"

up="$(git rev-parse "upstream/$UPSTREAM_BRANCH")"
base="$(git rev-parse "origin/$BASE_BRANCH")"
if git merge-base --is-ancestor "$up" "$base"; then
  echo "origin/$BASE_BRANCH 已包含上游 ${up:0:9}，无需同步。"
  exit 0
fi
prev="$(git merge-base "$base" "$up")"
echo "上游 ${prev:0:9} → ${up:0:9}，基于 origin/$BASE_BRANCH ${base:0:9} 生成同步分支 $SYNC_BRANCH"

start_ref="$(git symbolic-ref --quiet --short HEAD || git rev-parse HEAD)"
restore() { git checkout --quiet "$start_ref" 2>/dev/null || true; }
trap restore EXIT

git checkout --quiet -B "$SYNC_BRANCH" "$base"

# The fork only adds files under website/i18n/zh-Hans, zh-sync/ and its own
# workflow. On a conflict, keep our side for those and upstream's side for
# everything else; the report below still flags the English changes.
auto_resolved=""
if ! git merge --no-ff --no-edit -m "Merge upstream ${up:0:9} into $BASE_BRANCH" "$up" >/dev/null; then
  while IFS= read -r f; do
    [ -z "$f" ] && continue
    case "$f" in
      website/i18n/zh-Hans/*|zh-sync/*|.github/workflows/zh-sync.yml)
        if git cat-file -e ":2:$f" 2>/dev/null; then git checkout --ours -- "$f"; git add -- "$f"; else git rm --quiet -- "$f"; fi
        auto_resolved+="- \`$f\`（保留本仓库版本）"$'\n' ;;
      *)
        if git cat-file -e ":3:$f" 2>/dev/null; then git checkout --theirs -- "$f"; git add -- "$f"; else git rm --quiet -- "$f"; fi
        auto_resolved+="- \`$f\`（采用上游版本）"$'\n' ;;
    esac
  done < <(git diff --name-only --diff-filter=U)
  git commit --quiet --no-edit
fi

if [ "$WRITE_TRANSLATIONS" = 1 ]; then
  (cd website && npx --no-install docusaurus write-translations --locale zh-Hans >/dev/null)
fi
python3 zh-sync/zh_sync.py status --markdown zh-sync/STATUS.md >/dev/null
git add zh-sync/STATUS.md website/i18n/zh-Hans
if ! git diff --cached --quiet; then
  git commit --quiet -m "chore(zh-sync): 更新翻译状态与待翻译的界面文案"
fi

body="$(mktemp)"
{
  echo "自动同步上游 \`rrousselGit/riverpod@${up:0:9}\`。合并本 PR 时请使用 **Create a merge commit**（不要 squash / rebase），否则下次同步会重复出现这些提交。"
  echo
  echo "合并后在本地按需翻译：\`python3 zh-sync/zh_sync.py show <文档 id>\` 查看需要改的段落，改完 \`python3 zh-sync/zh_sync.py mark <文档 id>\`。完整流程见 \`zh-sync/README.md\`。"
  echo
  if [ -n "$auto_resolved" ]; then
    echo "### ⚠️ 自动解决的合并冲突"
    echo
    echo "$auto_resolved"
  fi
  python3 zh-sync/zh_sync.py report --from "$prev" --to HEAD --max-chars 50000
  echo
  echo "### 界面文案"
  echo
  python3 zh-sync/zh_sync.py ui
  echo
  echo "全部文档的状态见本分支的 \`zh-sync/STATUS.md\`。"
} > "$body"

if [ "$DRY_RUN" = 1 ]; then
  echo "DRY_RUN：分支 $SYNC_BRANCH 已在本地生成，PR 正文："
  cat "$body"
  exit 0
fi

if ! git diff --quiet "$base" HEAD -- .github/workflows && [ -n "${GITHUB_ACTIONS:-}" ] && [ -z "${HAS_SYNC_TOKEN:-}" ]; then
  echo "::error::上游改动了 .github/workflows，默认的 GITHUB_TOKEN 无权推送这类提交。" \
       "请在仓库 Secrets 中配置带 workflow 权限的 ZH_SYNC_TOKEN，或在本地运行 zh-sync/sync_upstream.sh。"
  exit 1
fi

git push --quiet --force origin "HEAD:refs/heads/$SYNC_BRANCH"

title="chore(zh-sync): 同步上游 ${up:0:9}"
pr="$(gh pr list -R "$REPO" --head "$SYNC_BRANCH" --base "$BASE_BRANCH" --state open --json number -q '.[0].number')"
if [ -n "$pr" ]; then
  gh pr edit "$pr" -R "$REPO" --title "$title" --body-file "$body" >/dev/null
  echo "已更新 PR #$pr"
else
  gh pr create -R "$REPO" --base "$BASE_BRANCH" --head "$SYNC_BRANCH" --title "$title" --body-file "$body"
fi
