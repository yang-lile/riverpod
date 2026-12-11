#!/usr/bin/env bash
# Build the branch that would be proposed to rrousselGit/riverpod and, with
# PUSH=1, open a DRAFT pull request for it INSIDE THIS FORK (never upstream):
#
#   zh-hans-upstream-<hash>  →  upstream (mirror of rrousselGit/riverpod:master)
#
# so its diff is exactly what an upstream PR would contain. Run by
# .github/workflows/zh-upstream-pr.yml after each sync; or locally:
#
#   zh-sync/upstream_pr.sh          # build + check the branch locally, push nothing
#   PUSH=1 zh-sync/upstream_pr.sh   # also push it and open the fork-internal draft PR
#
# <hash> is the last master commit touching website/i18n/zh-Hans, so the same
# translation content always maps to the same branch and is proposed only once.
# A newer draft supersedes (closes) older open ones; branches are never deleted
# automatically, because one may already back a manually opened upstream PR. Never merge these PRs: the
# mirror branch must stay identical to upstream.
#
# Core rule: this script never writes to rrousselGit/riverpod. Publishing is
# a manual click on the compare link in the draft PR (or a manual gh command).

set -euo pipefail

BASE_BRANCH="${BASE_BRANCH:-master}"
MIRROR_BRANCH="${MIRROR_BRANCH:-upstream}"
PUSH="${PUSH:-0}"
SKIP_BUILD="${SKIP_BUILD:-0}"

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
REPO="${REPO:-$(git remote get-url origin | sed -E 's#(git@github.com:|https://github.com/)##; s#\.git$##')}"
ZH=website/i18n/zh-Hans

git remote get-url upstream >/dev/null 2>&1 || git remote add upstream https://github.com/rrousselGit/riverpod.git
git fetch --quiet upstream master
git fetch --quiet origin "$BASE_BRANCH"
up="$(git rev-parse upstream/master)"
src="origin/${BASE_BRANCH}"

if git diff --quiet "$up" "$src" -- "$ZH"; then
  echo "${BASE_BRANCH} 的 zh-Hans 翻译与上游一致，无需提交。"
  exit 0
fi

H="$(git log -1 --format=%H "$src" -- "$ZH" | cut -c1-9)"
BRANCH="zh-hans-upstream-${H}"
if git ls-remote --exit-code --heads origin "$BRANCH" >/dev/null 2>&1; then
  echo "${BRANCH} 已存在：这批翻译（${H}）已经生成过 PR，跳过。"
  exit 0
fi
echo "翻译版本 ${H}，基于上游 ${up:0:9} 生成 ${BRANCH}"

wt_src="$(mktemp -d)"; wt="$(mktemp -d)"; out="$(mktemp -d)"; body="$(mktemp)"
cleanup() {
  git worktree remove --force "$wt_src" >/dev/null 2>&1 || true
  git worktree remove --force "$wt" >/dev/null 2>&1 || true
  git worktree prune; rm -rf "$out"
}
trap cleanup EXIT

# --- quality gates on the translation source (master) ------------------------
git worktree add --quiet --detach "$wt_src" "$src"
(
  cd "$wt_src"
  python3 zh-sync/zh_sync.py check || { echo "::error::有需要更新的译文（zh_sync.py check），不生成 PR。"; exit 1; }
  python3 zh-sync/zh_sync.py terms --check || { echo "::error::术语角标或摘要（description）不是最新的，请运行 zh_sync.py terms 后提交。"; exit 1; }
)

# --- the proposal branch: upstream + our zh-Hans directory only ---------------
git worktree add --quiet -B "$BRANCH" "$wt" "$up"
# exit 3 from the subshell = nothing to commit. set +e around it (and set -e
# again inside) so the outer shell can read the code; `( ... ) || rc=$?` would
# silently disable set -e inside the subshell.
set +e
(
  set -e
  cd "$wt"
  git rm -r -q --ignore-unmatch "$ZH" >/dev/null
  rm -rf "$ZH"
  git checkout "$src" -- "$ZH"
  # safety net: footnote links already point at upstream (zh_sync.py TERMS_URL); rewrite any fork link
  grep -rlF "github.com/${REPO}/blob/" "$ZH" | while IFS= read -r f; do
    perl -pi -e "s#github\\.com/\\Q${REPO}\\E/blob/[^/]+/website/i18n/zh-Hans/#github.com/rrousselGit/riverpod/blob/master/website/i18n/zh-Hans/#g" "$f"
  done || true
  if [ -d "$ROOT/website/node_modules" ]; then
    ln -s "$ROOT/website/node_modules" website/node_modules
    (cd website && node meta_generator.js >/dev/null)
    if [ "$SKIP_BUILD" != 1 ]; then
      echo "构建 zh-Hans 站点检查 MDX 语法和失效链接……"
      (cd website && npx --no-install docusaurus build --locale zh-Hans --out-dir "$out" >/dev/null 2>"$out.log") \
        || { tail -30 "$out.log"; echo "::error::zh-Hans 构建失败，不生成 PR。"; exit 1; }
    fi
    rm website/node_modules
  else
    echo "提示：website/node_modules 不存在，跳过 documents_meta.js 重新生成和构建检查。" >&2
  fi
  git add -A "$ZH" website/src/documents_meta.js
  # only the footnote links differed: after rewriting them, upstream already has it all
  git diff --cached --quiet && exit 3
  git -c user.name="$(git -C "$ROOT" config user.name || echo zh-sync)" \
      -c user.email="$(git -C "$ROOT" config user.email || echo zh-sync@localhost)" \
      commit --quiet -m "docs(zh-Hans): update Simplified Chinese translation" \
      -m "Source: ${REPO}@$(git rev-parse "$src" | cut -c1-12) (translation ${H})"
)
rc=$?
set -e
if [ "$rc" = 3 ]; then
  echo "zh-Hans 翻译在替换链接后与上游一致，无需提交。"
  exit 0
fi
[ "$rc" = 0 ] || exit "$rc"

changes="$(git diff --name-status "$up" "$BRANCH" -- "$ZH" | awk -F'\t' '{ sub("^website/i18n/zh-Hans/(docusaurus-plugin-content-docs/current/)?", "", $NF); print $1 "\t" $NF }')"
added=$(echo "$changes" | grep -c '^A' || true)
modified=$(echo "$changes" | grep -c '^M' || true)
deleted=$(echo "$changes" | grep -c '^D' || true)

# description for the (manual) upstream PR. The full introduction
# (UPSTREAM_PR.md) is meant for the first PR only; once upstream contains our
# TERMINOLOGY.md, that PR was merged and the short UPSTREAM_PR_UPDATE.md is used.
if git cat-file -e "$up:$ZH/TERMINOLOGY.md" 2>/dev/null; then
  template=zh-sync/UPSTREAM_PR_UPDATE.md
else
  template=zh-sync/UPSTREAM_PR.md
fi
# upstream PRs that changed the English originals of the changed pages since
# upstream last received a translation (squash-merge subjects end in "(#1234)")
followup=""
last_zh="$(git log -1 --format=%H "$up" -- "$ZH")"
en_files="$(git diff --name-only "$up" "$BRANCH" -- "$ZH/docusaurus-plugin-content-docs/current" \
  | sed "s#^${ZH}/docusaurus-plugin-content-docs/current/#website/docs/#")"
if [ -n "$last_zh" ] && [ -n "$en_files" ]; then
  # shellcheck disable=SC2086 # paths have no spaces
  prs="$( (git log --format=%s "$last_zh..$up" -- $en_files | grep -oE '\(#[0-9]+\)$' || true) \
    | tr -d '()' | sort -t'#' -k2 -n -u | paste -sd ' ' - | sed 's/ /, /g')"
  [ -z "$prs" ] || followup="Follows the English changes from ${prs}."
fi
if git diff --quiet "$up" "$BRANCH" -- website/src/documents_meta.js; then
  meta_changed=0
  meta="Only \`${ZH}/**\` is changed (\`website/src/documents_meta.js\` needs no update: no page is newly up to date or outdated)."
else
  meta_changed=1
  meta="Only \`${ZH}/**\` is changed, plus \`website/src/documents_meta.js\`, regenerated with \`node meta_generator.js\`."
fi
docs=$(git ls-tree -r --name-only "$BRANCH" -- "$ZH/docusaurus-plugin-content-docs/current" | grep -c '\.mdx$' || true)
snippets=$(git ls-tree -r --name-only "$BRANCH" -- "$ZH/docusaurus-plugin-content-docs/current" | grep -cE '\.(dart|ts|tsx)$' || true)
stale_before=$(git show "$up:website/src/documents_meta.js" 2>/dev/null | grep -c '"countryCode":"zh-Hans"' || true)
stale_after=$(git show "$BRANCH:website/src/documents_meta.js" 2>/dev/null | grep -c '"countryCode":"zh-Hans"' || true)
upstream_body="$(mktemp)"
sed '1,/^-->$/d' "$template" | sed -e "s#{{UP}}#${up:0:9}#g; s#{{H}}#${H}#g; s#{{FORK}}#${REPO}#g" \
  -e "s#{{ADDED}}#${added}#g; s#{{MODIFIED}}#${modified}#g; s#{{DELETED}}#${deleted}#g" \
  -e "s#{{DOCS}}#${docs}#g; s#{{SNIPPETS}}#${snippets}#g" \
  -e "s#{{STALE_BEFORE}}#${stale_before}#g; s#{{STALE_AFTER}}#${stale_after}#g" > "$upstream_body"
# these may contain '#': substitute via the environment instead of sed
FOLLOWUP="$followup" META="$meta" perl -0pi -e \
  's/^\{\{FOLLOWUP\}\}\n//mg unless length $ENV{FOLLOWUP}; s/\{\{FOLLOWUP\}\}/$ENV{FOLLOWUP}/g; s/\{\{META\}\}/$ENV{META}/g' "$upstream_body"
sed -i.bak '/^## docs(zh-Hans)/d' "$upstream_body" && rm -f "$upstream_body.bak"

if [ "$PUSH" != 1 ]; then
  echo "已在本地生成分支 ${BRANCH}（新增 ${added} / 修改 ${modified} / 删除 ${deleted}），未推送。"
  echo "查看：git diff upstream/master ${BRANCH} --stat"
  echo "上游 PR 说明：${upstream_body}"
  exit 0
fi

git push --quiet origin "${BRANCH}:refs/heads/${BRANCH}"

old_prs="$(gh pr list -R "$REPO" --base "$MIRROR_BRANCH" --state open --json number,headRefName \
  -q '.[] | select(.headRefName | startswith("zh-hans-upstream-")) | .number')"

{
  echo "> **预览用，不要合并。** 合并会破坏 \`${MIRROR_BRANCH}\` 镜像分支。本 PR 的 diff 就是提交给 \`rrousselGit/riverpod\` 时的全部内容。"
  echo
  echo "- 翻译版本：\`${H}\`（${BASE_BRANCH} 上最后一次改动 \`${ZH}\` 的提交）"
  echo "- 基于上游：\`rrousselGit/riverpod@${up:0:9}\`"
  echo "- 改动：新增 ${added} / 修改 ${modified} / 删除 ${deleted} 个文件$([ "$meta_changed" = 1 ] && echo '；另含重新生成的 `website/src/documents_meta.js`' || echo '；`website/src/documents_meta.js` 无需改动')"
  echo "- 已通过：\`zh_sync.py check\`、\`zh_sync.py terms --check\`$([ "$SKIP_BUILD" = 1 ] || echo '、`docusaurus build --locale zh-Hans`')"
  if [ -n "$old_prs" ]; then
    echo "- 取代：$(echo "$old_prs" | sed 's/^/#/' | paste -sd ' ' -)"
  fi
  echo
  echo "### 发布到上游（手动）"
  echo
  echo "自动流程到此为止，不会向 \`rrousselGit/riverpod\` 做任何操作。确认要发布时："
  echo
  echo "1. 复制下面“上游 PR 说明”的全部内容，打开 [GitHub 比较页面](https://github.com/rrousselGit/riverpod/compare/master...${REPO%%/*}:${REPO##*/}:${BRANCH}?expand=1)，"
  echo "   检查 diff，粘贴说明，**逐项人工确认并勾选 Checklist** 后，自己点 **Create pull request**；"
  echo "2. 或把说明存成 \`body.md\`，在本地运行："
  echo
  echo '```bash'
  echo "gh pr create -R rrousselGit/riverpod --base master --head ${REPO%%/*}:${BRANCH} --title \"docs(zh-Hans): update Simplified Chinese translation\" --body-file body.md"
  echo '```'
  echo
  echo "发布后关闭本草稿 PR 即可（不要合并），分支 \`${BRANCH}\` 要保留到上游 PR 合并为止。"
  echo
  echo "### 上游 PR 说明（复制用，模板见 \`${template}\`）"
  echo
  echo '````markdown'
  cat "$upstream_body"
  echo '````'
  echo
  echo "<details><summary>文件列表</summary>"
  echo
  echo '```'
  echo "$changes" | head -200
  echo '```'
  echo "</details>"
} > "$body"

new_url="$(gh pr create -R "$REPO" --draft --base "$MIRROR_BRANCH" --head "$BRANCH" \
  --title "[预览，勿合并] zh-Hans 翻译 ${H}" --body-file "$body")"
echo "已创建草稿 PR：$new_url"

for n in $old_prs; do
  gh pr close "$n" -R "$REPO" --comment "已由 ${new_url} 取代。" >/dev/null
  echo "已关闭旧 PR #$n"
done
