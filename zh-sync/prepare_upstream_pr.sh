#!/usr/bin/env bash
# Build a clean branch for a pull request to rrousselGit/riverpod that only
# contains the zh-Hans translation (no zh-sync tooling, no fork workflow).
#
#   zh-sync/prepare_upstream_pr.sh [branch-name]   # default: zh-hans-docs-YYYYMMDD
#
# The branch starts from the latest upstream/master and takes
# website/i18n/zh-Hans from this fork's master, then regenerates
# website/src/documents_meta.js (titles + outdated-translation banner).
# Nothing is pushed: review it, then push the branch and open the PR yourself.

set -euo pipefail

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
SRC="${SRC:-master}"
BRANCH="${1:-zh-hans-docs-$(date +%Y%m%d)}"

if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "工作区有未提交的改动，请先提交或 stash。" >&2
  exit 1
fi

git remote get-url upstream >/dev/null 2>&1 || git remote add upstream https://github.com/rrousselGit/riverpod.git
git fetch --quiet upstream master

git checkout --quiet -B "$BRANCH" upstream/master
git rm -r --quiet --cached website/i18n/zh-Hans >/dev/null
rm -rf website/i18n/zh-Hans
git checkout "$SRC" -- website/i18n/zh-Hans

# 译者注里指向 fork 的 TERMINOLOGY.md 链接，在上游改成指向上游仓库。
FORK="$(git remote get-url origin | sed -E 's#(git@github.com:|https://github.com/)##; s#\.git$##')"
{ grep -rlF "github.com/$FORK/blob/master/website/i18n/zh-Hans/" website/i18n/zh-Hans || true; } | while IFS= read -r f; do
  perl -pi -e "s#github\.com/\Q$FORK\E/blob/master/website/i18n/zh-Hans/#github.com/rrousselGit/riverpod/blob/master/website/i18n/zh-Hans/#g" "$f"
done

if [ -d website/node_modules ]; then
  (cd website && node meta_generator.js)
else
  echo "提示：website/node_modules 不存在，跳过 documents_meta.js 重新生成（可在 website 下 yarn install 后运行 node meta_generator.js）。" >&2
fi

git add -A website/i18n/zh-Hans website/src/documents_meta.js
if git diff --cached --quiet; then
  echo "与上游相比没有中文翻译改动。"
  exit 0
fi
git commit --quiet -m "docs(zh-Hans): update Simplified Chinese translation"
git --no-pager diff --stat upstream/master HEAD | tail -3
cat <<MSG

已在本地生成分支 ${BRANCH}（基于 upstream/master，只包含 zh-Hans 翻译）。
检查无误后：
  git push origin $BRANCH
  gh pr create -R rrousselGit/riverpod --base master --head yang-lile:$BRANCH
MSG
