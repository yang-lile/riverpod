#!/usr/bin/env bash
# Local fallback for when the sync PR (upstream → master) has conflicts:
# merge upstream into local master, keep our side for the translation and the
# zh-sync tooling, upstream's side for everything else. Does not push.
#
#   zh-sync/merge_upstream.sh
#   # review, preview/build, then: git push origin master

set -euo pipefail

BASE_BRANCH="${BASE_BRANCH:-master}"
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"

if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "工作区有未提交的改动，请先提交或 stash。" >&2
  exit 1
fi

git remote get-url upstream >/dev/null 2>&1 || git remote add upstream https://github.com/rrousselGit/riverpod.git
git fetch --quiet upstream master
git fetch --quiet origin "$BASE_BRANCH"
git checkout --quiet "$BASE_BRANCH"
if [ "$(git rev-parse HEAD)" != "$(git rev-parse "origin/${BASE_BRANCH}")" ]; then
  echo "本地 ${BASE_BRANCH} 与 origin/${BASE_BRANCH} 不一致，请先同步（git pull --ff-only 或推送本地提交）。" >&2
  exit 1
fi

up="$(git rev-parse upstream/master)"
if git merge-base --is-ancestor "$up" HEAD; then
  echo "已包含上游 ${up:0:9}，无需合并。"
  exit 0
fi

if ! git merge --no-ff --no-edit -m "Merge upstream ${up:0:9} into ${BASE_BRANCH}" "$up"; then
  while IFS= read -r f; do
    [ -z "$f" ] && continue
    case "$f" in
      website/i18n/zh-Hans/*|zh-sync/*|.github/workflows/zh-*)
        if git cat-file -e ":2:$f" 2>/dev/null; then git checkout --ours -- "$f"; git add -- "$f"; else git rm --quiet -- "$f"; fi
        echo "冲突：$f（保留本仓库版本）" ;;
      *)
        if git cat-file -e ":3:$f" 2>/dev/null; then git checkout --theirs -- "$f"; git add -- "$f"; else git rm --quiet -- "$f"; fi
        echo "冲突：$f（采用上游版本）" ;;
    esac
  done < <(git diff --name-only --diff-filter=U)
  git commit --quiet --no-edit
fi

if [ -d website/node_modules ]; then
  (cd website && npx --no-install docusaurus write-translations --locale zh-Hans >/dev/null)
  git add website/i18n/zh-Hans
  git diff --cached --quiet || git commit --quiet -m "chore(zh-Hans): 补齐新增的界面文案 key"
fi
python3 zh-sync/zh_sync.py status --markdown zh-sync/STATUS.md >/dev/null
git add zh-sync/STATUS.md
git diff --cached --quiet || git commit --quiet -m "chore(zh-sync): 更新翻译状态"

echo
echo "已在本地合并上游 ${up:0:9}。检查（建议 cd website && npx docusaurus build --locale zh-Hans）后："
echo "  git push origin ${BASE_BRANCH}"
