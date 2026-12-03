#!/usr/bin/env bash
# Follow-up changes for an upstream pull request that is ALREADY OPEN, e.g.
# after review feedback. The PR's head is a branch of this fork
# (zh-hans-upstream-<hash>); pushing a new commit to that branch updates the
# PR. This script builds that commit: the branch + master's current
# website/i18n/zh-Hans (fork links rewritten) + regenerated documents_meta.js.
#
#   zh-sync/update_upstream_pr.sh zh-hans-upstream-ddfc76720          # build locally, push nothing
#   PUSH=1 zh-sync/update_upstream_pr.sh zh-hans-upstream-ddfc76720   # push = update the upstream PR
#
# Never run by CI: pushing updates a pull request that upstream maintainers
# see, so it is always a manual, deliberate step. Adds a commit on top of the
# branch (no rebase, no force push), so review comments keep their context.
# Environment: MESSAGE (commit message), SKIP_BUILD=1, PUSH=1.

set -euo pipefail

BRANCH="${1:?用法：zh-sync/update_upstream_pr.sh <已开 PR 的分支名，如 zh-hans-upstream-ddfc76720>}"
BASE_BRANCH="${BASE_BRANCH:-master}"
PUSH="${PUSH:-0}"
SKIP_BUILD="${SKIP_BUILD:-0}"
MESSAGE="${MESSAGE:-docs(zh-Hans): address review feedback}"

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
REPO="${REPO:-$(git remote get-url origin | sed -E 's#(git@github.com:|https://github.com/)##; s#\.git$##')}"
ZH=website/i18n/zh-Hans

git fetch --quiet origin "$BASE_BRANCH" "$BRANCH"
src="origin/${BASE_BRANCH}"
head="origin/${BRANCH}"

# quality gates on the translation source (master)
wt_src="$(mktemp -d)"; wt="$(mktemp -d)"; out="$(mktemp -d)"
cleanup() {
  git worktree remove --force "$wt_src" >/dev/null 2>&1 || true
  git worktree remove --force "$wt" >/dev/null 2>&1 || true
  git worktree prune; rm -rf "$out"
}
trap cleanup EXIT
git worktree add --quiet --detach "$wt_src" "$src"
(
  cd "$wt_src"
  python3 zh-sync/zh_sync.py check || { echo "有需要更新的译文（zh_sync.py check），先在 master 上改好。"; exit 1; }
  python3 zh-sync/zh_sync.py terms --check || { echo "术语角标或摘要不是最新的，先运行 zh_sync.py terms 并提交。"; exit 1; }
)

# new commit on top of the PR branch
git worktree add --quiet --detach "$wt" "$head"
(
  cd "$wt"
  git rm -r -q --ignore-unmatch "$ZH" >/dev/null
  rm -rf "$ZH"
  git checkout "$src" -- "$ZH"
  grep -rlF "github.com/${REPO}/blob/" "$ZH" | while IFS= read -r f; do
    perl -pi -e "s#github\\.com/\\Q${REPO}\\E/blob/[^/]+/website/i18n/zh-Hans/#github.com/rrousselGit/riverpod/blob/master/website/i18n/zh-Hans/#g" "$f"
  done || true
  if [ -d "$ROOT/website/node_modules" ]; then
    ln -s "$ROOT/website/node_modules" website/node_modules
    (cd website && node meta_generator.js >/dev/null)
    if [ "$SKIP_BUILD" != 1 ]; then
      echo "构建 zh-Hans 站点……"
      (cd website && npx --no-install docusaurus build --locale zh-Hans --out-dir "$out" >/dev/null 2>"$out.log") \
        || { tail -30 "$out.log"; echo "zh-Hans 构建失败，不提交。"; exit 1; }
    fi
    rm website/node_modules
  else
    echo "提示：website/node_modules 不存在，跳过 documents_meta.js 重新生成和构建检查。" >&2
  fi
  git add -A "$ZH" website/src/documents_meta.js
  if git diff --cached --quiet; then
    echo "${BRANCH} 已经包含 ${BASE_BRANCH} 的最新译文，无需更新。"
    exit 0
  fi
  echo "相对 PR 当前版本的改动："
  git diff --cached --stat | tail -20
  git -c user.name="$(git -C "$ROOT" config user.name || echo zh-sync)" \
      -c user.email="$(git -C "$ROOT" config user.email || echo zh-sync@localhost)" \
      commit --quiet -m "$MESSAGE" \
      -m "Source: ${REPO}@$(git rev-parse "$src" | cut -c1-12)"
  new="$(git rev-parse HEAD)"
  if [ "$PUSH" != 1 ]; then
    echo "已在本地生成提交 ${new:0:9}（未推送）。确认无误后用 PUSH=1 重新运行，推送后上游 PR 会自动更新。"
    exit 0
  fi
  # plain push: fails instead of overwriting if the branch moved
  git push --quiet origin "HEAD:refs/heads/${BRANCH}"
  echo "已推送 ${new:0:9} 到 ${REPO}:${BRANCH}，对应的上游 PR 已更新。"
)
