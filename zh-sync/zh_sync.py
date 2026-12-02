#!/usr/bin/env python3
"""Track English → Simplified Chinese (zh-Hans) documentation drift for the
Riverpod website.

English (``website/docs``) is the source of truth. Every zh-Hans document keeps
the English it was translated from in ``<!--- ... -->`` comments placed before
each translated block. This script compares those comments with the current
English text, line by line, so it can tell exactly which English paragraphs
are new or changed and which Chinese paragraphs are stale. It also records,
per document, the English commit a translation was last synced with
(``zh-sync/state.json``) so the full English diff since then is one command
away.

Only the standard library is used (Python 3.8+), so it runs anywhere.

Commands (run from anywhere inside the repository):

  status [--markdown FILE] [--all]   Per-document overview; exit 1 if work remains with --strict
  show ID                            Missing / stale paragraphs and structure issues of one doc
  diff ID                            English git diff since the recorded sync commit
  mark ID... | --all-ok              Record docs as synced with the current English
  report --from REV --to REV         Markdown report of the English docs changed in a range
  check                              Exit 1 if any translated doc has issues (for CI)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

LOCALE = "zh-Hans"
EN_DIR = "website/docs"
ZH_DIR = f"website/i18n/{LOCALE}/docusaurus-plugin-content-docs/current"
STATE_FILE = "zh-sync/state.json"
UI_DIR = f"website/i18n/{LOCALE}"
CJK = re.compile(r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]")


# --------------------------------------------------------------------------
# helpers


def repo_root() -> Path:
    out = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=True,
        cwd=Path(__file__).resolve().parent,
    )
    return Path(out.stdout.strip())


ROOT = repo_root()


def git(*args: str, check: bool = True) -> str:
    out = subprocess.run(
        ["git", *args], capture_output=True, text=True, cwd=ROOT, check=False
    )
    if check and out.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed:\n{out.stderr}")
    return out.stdout


def load_state() -> dict:
    p = ROOT / STATE_FILE
    if p.exists():
        return json.loads(p.read_text("utf-8"))
    return {"docs": {}}


def save_state(state: dict) -> None:
    state["docs"] = dict(sorted(state["docs"].items()))
    (ROOT / STATE_FILE).write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n", "utf-8"
    )


def doc_id(path: Path, base: Path) -> str:
    return path.relative_to(base).with_suffix("").as_posix()


def en_path(i: str) -> Path:
    return ROOT / EN_DIR / f"{i}.mdx"


def zh_path(i: str) -> Path:
    return ROOT / ZH_DIR / f"{i}.mdx"


def rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


def norm(line: str) -> str:
    return re.sub(r"\s+", " ", line).strip()


# --------------------------------------------------------------------------
# parsing

FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def split_frontmatter(text: str) -> Tuple[Dict[str, str], List[str], int]:
    """Returns (frontmatter, body lines, line number of the first body line)."""
    m = FRONTMATTER.match(text)
    fm: Dict[str, str] = {}
    if not m:
        return fm, text.split("\n"), 1
    for line in m.group(1).split("\n"):
        if ":" in line and not line.startswith((" ", "\t", "#")):
            k, v = line.split(":", 1)
            fm[k.strip()] = v.strip().strip("\"'")
    offset = m.group(0).count("\n")
    return fm, text[m.end():].split("\n"), offset + 1


@dataclass
class Parsed:
    fm: Dict[str, str]
    prose: List[Tuple[int, str]] = field(default_factory=list)  # (line, text)
    comments: List[Tuple[int, int, List[str]]] = field(default_factory=list)
    code: List[Tuple[int, str]] = field(default_factory=list)
    imports: List[Tuple[int, str]] = field(default_factory=list)
    jsx: List[Tuple[int, str]] = field(default_factory=list)
    admonitions: List[Tuple[int, str]] = field(default_factory=list)
    refs: List[Tuple[int, str]] = field(default_factory=list)  # [label]: url
    jsx_blocks: List[Tuple[int, str]] = field(default_factory=list)  # multi-line <Tag ...>
    blank_issues: List[int] = field(default_factory=list)  # <!--- without a blank line before


FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})")
JSX_LINE = re.compile(
    r"^\s*</?[A-Za-z][\w.]*(\s|/?>|$)"  # <Tag ...> / </Tag>
    r"|^\s*/?>\s*$"  # closing of a multi-line tag
    r"|^\s*\{.*\}\s*$"  # {expression}
    r"|^\s*[\w-]+=(\{.*\}?|\".*\"|'.*')\s*/?>?\s*$"  # attribute line
    r"|^\s*\.\.\.\w+|^\s*[\w.]+[,}]\s*$"  # spread / object continuation
)


def parse(text: str, translated: bool) -> Parsed:
    fm, lines, first = split_frontmatter(text)
    p = Parsed(fm)
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        ln = first + i
        s = line.strip()

        m = FENCE.match(line)
        if m:
            fence = m.group(2)
            j = i + 1
            while j < n and not lines[j].strip().startswith(fence):
                j += 1
            p.code.append((ln, "\n".join(x.rstrip() for x in lines[i : j + 1])))
            i = j + 1
            continue

        if s.startswith("<!--"):
            j = i
            while j < n and "-->" not in lines[j]:
                j += 1
            block = lines[i : j + 1]
            if translated and s.startswith("<!---") and i > 0 and lines[i - 1].strip():
                p.blank_issues.append(ln)
            if translated and s.startswith("<!---"):
                inner = "\n".join(block)
                inner = inner.split("<!---", 1)[1].rsplit("-->", 1)[0]
                p.comments.append((ln, first + j, inner.split("\n")))
            i = j + 1
            continue

        if re.match(r"^(export\s+)?(const|let|var|function)\s", line):
            j, depth = i, 0
            while j < n:
                depth += lines[j].count("{") + lines[j].count("(") - lines[j].count("}") - lines[j].count(")")
                if depth <= 0 and lines[j].rstrip().endswith((";", "}", ")")):
                    break
                j += 1
            p.code.append((ln, "```js-top\n" + "\n".join(x.rstrip() for x in lines[i : j + 1]) + "\n```"))
            i = j + 1
            continue

        if re.match(r"^(import|export)\s", line):
            j = i
            stmt = [line]
            while j < n and not re.search(r"""(['"];?\s*$)|(;\s*$)""", lines[j]):
                j += 1
                if j < n:
                    stmt.append(lines[j])
            p.imports.append((ln, " ".join(x.strip() for x in stmt)))
            i = j + 1
            continue

        if re.match(r"^\s*<[A-Za-z][\w.]*", line) and not s.endswith(">"):
            j = jsx_block_end(lines, i)
            name = re.match(r"^\s*<([\w.]+)", line).group(1)
            p.jsx_blocks.append((ln, name))
            i = j + 1
            continue

        if re.match(r"^\s*\[[^\]]+\]:\s*\S", line):
            p.refs.append((ln, norm(line)))
        elif s.startswith(":::"):
            p.admonitions.append((ln, s[3:].split(" ")[0]))
        elif JSX_LINE.match(line):
            p.jsx.append((ln, norm(line)))
        elif s:
            p.prose.append((ln, line))
        i += 1
    return p


def jsx_block_end(lines: List[str], i: int) -> int:
    """Index of the last line of a JSX element whose opening tag spans
    several lines, skipping template literals and nested braces."""
    depth = 0
    in_tpl = False
    j = i
    while j < len(lines):
        for ch in lines[j]:
            if ch == "`":
                in_tpl = not in_tpl
            elif not in_tpl and ch in "{[(":
                depth += 1
            elif not in_tpl and ch in "}])":
                depth -= 1
        if not in_tpl and depth <= 0 and lines[j].rstrip().endswith(">"):
            return j
        j += 1
    return len(lines) - 1


HEADING = re.compile(r"^(#{2,6})\s+(.*?)\s*$")
EXPLICIT_ID = re.compile(r"\s*\{#([^}]+)\}\s*$")


def slugify(text: str) -> str:
    """Approximation of github-slugger, which Docusaurus uses for anchors."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)  # [label](url) -> label
    text = re.sub(r"<[^>]+>", "", text)  # inline tags
    text = text.replace("`", "").lower()
    text = re.sub(r"[^\w\- \u4e00-\u9fff]", "", text)
    return text.replace(" ", "-")


def heading_anchors(prose: List[Tuple[int, str]]) -> List[Tuple[int, str, str]]:
    """(line, heading text, anchor) of every ##..###### heading."""
    out = []
    seen: Dict[str, int] = {}
    for ln, t in prose:
        m = HEADING.match(t)
        if not m:
            continue
        title = m.group(2)
        e = EXPLICIT_ID.search(title)
        if e:
            anchor = e.group(1)
        else:
            anchor = slugify(title)
            if anchor in seen:
                seen[anchor] += 1
                anchor = f"{anchor}-{seen[anchor]}"
            else:
                seen[anchor] = 0
        out.append((ln, t.strip(), anchor))
    return out


IMPORT_FROM = re.compile(r"""from\s+["']([^"']+)["']|^import\s+["']([^"']+)["']""")


def import_target(stmt: str, doc: str) -> Optional[str]:
    m = IMPORT_FROM.search(stmt)
    if not m:
        return None
    target = m.group(1) or m.group(2)
    loader = ""
    if "!" in target:  # webpack loaders: "!!raw-loader!./x", "raw-loader!./x"
        loader, target = target.rsplit("!", 1)
        loader += "!"
    if target.startswith("@site/"):
        target = "/" + target[len("@site/") :]
    if target.startswith("."):
        base = Path("/docs") / Path(doc).parent
        target = os.path.normpath(str(base / target))
    return loader + target


def code_key(block: str) -> Tuple[str, str]:
    """(fence info, code) with indentation and `//` comments removed, so a
    translated code comment or a re-indented block still matches."""
    lines = block.split("\n")
    info = lines[0].strip().lstrip("`~").strip()
    body = []
    for x in lines[1:-1]:
        x = re.sub(r"(^|\s)//.*$", "", x).strip()
        if x:
            body.append(x)
    return info, "\n".join(body)


# --------------------------------------------------------------------------
# analysis


@dataclass
class Hunk:
    start: int
    end: int
    lines: List[str]


@dataclass
class Analysis:
    id: str
    status: str  # missing | outdated | review | ok | orphan
    en_version: int = 0
    zh_version: int = 0
    coverage: float = 0.0
    missing: List[Hunk] = field(default_factory=list)  # English lines not translated
    stale: List[Hunk] = field(default_factory=list)  # zh comments not in English
    structure: List[str] = field(default_factory=list)
    synced_commit: Optional[str] = None
    en_commit: Optional[str] = None
    commits_since: int = 0
    reasons: List[str] = field(default_factory=list)


def group_hunks(items: List[Tuple[int, str]], gap: int = 2) -> List[Hunk]:
    hunks: List[Hunk] = []
    for ln, text in items:
        if hunks and ln - hunks[-1].end <= gap:
            hunks[-1].end = ln
            hunks[-1].lines.append(text)
        else:
            hunks.append(Hunk(ln, ln, [text]))
    return hunks


def last_commit(path: Path) -> Optional[str]:
    out = git("log", "-1", "--format=%H", "--", rel(path), check=False).strip()
    return out or None


def as_int(v: Optional[str]) -> int:
    try:
        return int(v or 0)
    except ValueError:
        return 0


def analyze(i: str, state: dict) -> Analysis:
    en = en_path(i)
    zh = zh_path(i)
    if not en.exists():
        return Analysis(i, "orphan", reasons=["英文原文已不存在"])
    en_p = parse(en.read_text("utf-8"), translated=False)
    a = Analysis(i, "missing", en_version=as_int(en_p.fm.get("version")))
    a.en_commit = last_commit(en)
    if not zh.exists():
        a.reasons.append("尚未翻译")
        return a

    zh_p = parse(zh.read_text("utf-8"), translated=True)
    a.zh_version = as_int(zh_p.fm.get("version"))

    covered = {norm(x) for _, _, block in zh_p.comments for x in block if norm(x)}
    en_lines = {norm(t) for _, t in en_p.prose}
    missing = [(ln, t) for ln, t in en_p.prose if norm(t) not in covered]
    a.missing = group_hunks(missing)
    a.coverage = 1 - len(missing) / max(1, len(en_p.prose))
    for start, end, block in zh_p.comments:
        texts = [x for x in block if norm(x)]
        if any(norm(x) not in en_lines for x in texts):
            a.stale.append(Hunk(start, end, texts))

    # structure: code blocks, imports, JSX, admonitions must mirror English
    zh_code = [code_key(c) for _, c in zh_p.code]
    zh_bodies = [b for _, b in zh_code]
    for ln, c in en_p.code:
        info, body = code_key(c)
        if (info, body) in zh_code:
            zh_code.remove((info, body))
            zh_bodies.remove(body)
        elif body in zh_bodies:
            idx = zh_bodies.index(body)
            a.structure.append(f"英文第 {ln} 行代码块的标记应为 ```{info}（译文为 ```{zh_code[idx][0]}）")
            zh_code.pop(idx)
            zh_bodies.pop(idx)
        else:
            a.structure.append(f"英文第 {ln} 行的代码块（```{info}）在译文中找不到对应副本")
    zh_refs = {t for _, t in zh_p.refs}
    for ln, t in en_p.refs:
        if t not in zh_refs:
            a.structure.append(f"缺少链接定义：{t}")
    en_imp = {t for _, s in en_p.imports if (t := import_target(s, i))}
    zh_imp = {t for _, s in zh_p.imports if (t := import_target(s, i))}
    for t in sorted(en_imp - zh_imp):
        a.structure.append(f"缺少 import：{t}")
    for t in sorted(zh_imp - en_imp):
        a.structure.append(f"多余 import（英文已删除？）：{t}")
    zh_jsx = [t for _, t in zh_p.jsx]
    for ln, t in en_p.jsx:
        if t in zh_jsx:
            zh_jsx.remove(t)
        else:
            a.structure.append(f"英文第 {ln} 行的组件标签在译文中找不到：{t}")
    zh_ids = {e.group(1) for _, t in zh_p.prose if HEADING.match(t) and (e := EXPLICIT_ID.search(t))}
    for ln, t, anchor in heading_anchors(en_p.prose):
        if anchor not in zh_ids:
            a.structure.append(f"英文第 {ln} 行标题“{t}”对应的中文标题需加锚点 {{#{anchor}}}")
    for ln in zh_p.blank_issues:
        a.structure.append(f"译文第 {ln} 行的 <!--- 注释前需要空一行（否则 MDX 会把它并入上一个列表项/段落，导致编译失败）")
    if [t for _, t in en_p.jsx_blocks] != [t for _, t in zh_p.jsx_blocks]:
        a.structure.append(
            "多行组件块数量/顺序与英文不一致："
            f"英文 {[t for _, t in en_p.jsx_blocks]}，译文 {[t for _, t in zh_p.jsx_blocks]}"
        )
    if [t for _, t in en_p.admonitions] != [t for _, t in zh_p.admonitions]:
        a.structure.append("提示块（:::）的数量或类型与英文不一致")

    a.synced_commit = state["docs"].get(i, {}).get("source_commit")
    if a.synced_commit and a.en_commit and a.synced_commit != a.en_commit:
        out = git("rev-list", "--count", f"{a.synced_commit}..{a.en_commit}", "--", rel(en), check=False)
        a.commits_since = as_int(out.strip())

    if a.zh_version < a.en_version:
        a.reasons.append(f"version {a.zh_version} < 英文 {a.en_version}")
    if a.missing:
        a.reasons.append(f"{sum(len(h.lines) for h in a.missing)} 行英文未翻译/已改动")
    if a.stale:
        a.reasons.append(f"{len(a.stale)} 段译文对应的英文已改动或删除")
    if a.structure:
        a.reasons.append(f"{len(a.structure)} 处结构不一致")
    if not zh_p.comments:
        a.reasons.append("旧格式：没有 <!--- 英文 --> 注释")

    if a.reasons:
        a.status = "outdated"
    elif not a.synced_commit:
        a.status = "review"
        a.reasons.append("内容比对一致，但 state.json 中没有同步记录，确认后 mark")
    elif a.commits_since:
        a.status = "review"
        a.reasons.append(f"同步后英文有 {a.commits_since} 次提交，比对一致，确认后 mark")
    else:
        a.status = "ok"
    return a


def all_ids() -> Tuple[List[str], List[str]]:
    en = sorted(doc_id(p, ROOT / EN_DIR) for p in (ROOT / EN_DIR).rglob("*.mdx"))
    zh = sorted(doc_id(p, ROOT / ZH_DIR) for p in (ROOT / ZH_DIR).rglob("*.mdx"))
    return en, [z for z in zh if z not in en]


STATUS_LABEL = {
    "missing": "🆕 未翻译",
    "outdated": "⚠️ 需更新",
    "review": "🔍 待确认",
    "ok": "✅ 已同步",
    "orphan": "🗑️ 英文已删除",
}


# --------------------------------------------------------------------------
# rendering


def render_status(analyses: List[Analysis]) -> str:
    out = ["| 文档 | 状态 | 段落覆盖 | 说明 |", "| --- | --- | --- | --- |"]
    for a in analyses:
        cov = "-" if a.status in ("missing", "orphan") else f"{a.coverage:.0%}"
        out.append(f"| `{a.id}` | {STATUS_LABEL[a.status]} | {cov} | {'；'.join(a.reasons)} |")
    counts: Dict[str, int] = {}
    for a in analyses:
        counts[a.status] = counts.get(a.status, 0) + 1
    summary = "，".join(f"{STATUS_LABEL[k]} {v}" for k, v in counts.items())
    return f"共 {len(analyses)} 篇：{summary}\n\n" + "\n".join(out) + "\n"


def render_detail(a: Analysis, max_lines: int = 40) -> str:
    out: List[str] = []
    zh = rel(zh_path(a.id))
    en = rel(en_path(a.id))
    if a.status == "missing":
        out.append(f"- 新建 `{zh}`，原文 `{en}`")
        return "\n".join(out) + "\n"
    for h in a.missing:
        out.append(f"- 英文 `{en}:{h.start}` 起需要（重新）翻译：")
        out.append("  ```text")
        out += [f"  {x}" for x in h.lines[:max_lines]]
        if len(h.lines) > max_lines:
            out.append(f"  ...（还有 {len(h.lines) - max_lines} 行）")
        out.append("  ```")
    for h in a.stale:
        out.append(f"- 译文 `{zh}:{h.start}-{h.end}` 的英文注释已过时，首行：`{h.lines[0][:100] if h.lines else ''}`")
    for s in a.structure:
        out.append(f"- {s}")
    if a.zh_version < a.en_version:
        out.append(f"- frontmatter `version` 需改为 {a.en_version}（`mark` 会自动处理）")
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------
# commands


def untranslated_ui(state: dict) -> List[Tuple[str, str, str]]:
    """(file, key, message) of UI strings (Docusaurus JSON) that still look
    English: several words and no Chinese character. Keys listed in
    state.json "ui_keep_english" are proper names and skipped."""
    keep = set(state.get("ui_keep_english", []))
    out = []
    for f in sorted((ROOT / UI_DIR).rglob("*.json")):
        data = json.loads(f.read_text("utf-8"))
        for k, v in data.items():
            msg = v.get("message", "") if isinstance(v, dict) else ""
            if k in keep or CJK.search(msg) or len(re.findall(r"[A-Za-z]{2,}", msg)) < 2:
                continue
            out.append((rel(f), k, msg))
    return out


def render_ui(items: List[Tuple[str, str, str]]) -> str:
    if not items:
        return "界面文案（Docusaurus JSON）均已翻译。\n"
    out = [f"界面文案（Docusaurus JSON）有 {len(items)} 条疑似未翻译：", "", "| 文件 | key | 当前文案 |", "| --- | --- | --- |"]
    out += [f"| `{f}` | `{k}` | {m} |" for f, k, m in items]
    return "\n".join(out) + "\n"


def cmd_ui(args) -> int:
    items = untranslated_ui(load_state())
    print(render_ui(items))
    return 1 if items and args.strict else 0


def cmd_status(args) -> int:
    state = load_state()
    en_ids, orphans = all_ids()
    analyses = [analyze(i, state) for i in en_ids + orphans]
    if not args.all:
        analyses = [a for a in analyses if a.status != "ok" or args.markdown]
    text = render_status(analyses)
    if args.markdown:
        header = (
            "# zh-Hans 翻译状态\n\n"
            "> 由 `python3 zh-sync/zh_sync.py status --markdown zh-sync/STATUS.md` 生成，请勿手改。\n"
            f"> 英文基准：`{git('rev-parse', '--short', 'HEAD').strip()}`\n\n"
        )
        ui = "\n## 界面文案\n\n" + render_ui(untranslated_ui(state))
        Path(args.markdown).write_text(header + "## 文档\n\n" + text + ui, "utf-8")
        print(f"已写入 {args.markdown}")
    else:
        print(text)
    return 1 if args.strict and any(a.status != "ok" for a in analyses) else 0


def cmd_show(args) -> int:
    a = analyze(args.id, load_state())
    print(f"{a.id}: {STATUS_LABEL[a.status]}  {'；'.join(a.reasons)}")
    print(f"  英文：{rel(en_path(a.id))}  (version {a.en_version}, 最近提交 {(a.en_commit or '-')[:10]})")
    print(f"  译文：{rel(zh_path(a.id))}  (version {a.zh_version}, 同步于 {(a.synced_commit or '未记录')[:10]})")
    print()
    print(render_detail(a, max_lines=10_000))
    return 0


def cmd_diff(args) -> int:
    state = load_state()
    base = args.since or state["docs"].get(args.id, {}).get("source_commit")
    if not base:
        print("state.json 没有这篇文档的同步记录，请用 --since <commit> 指定起点。", file=sys.stderr)
        return 1
    sys.stdout.write(git("diff", "--color=auto" if sys.stdout.isatty() else "--no-color",
                         base, "HEAD", "--", rel(en_path(args.id))))
    return 0


def set_version(path: Path, version: int) -> None:
    text = path.read_text("utf-8")
    m = FRONTMATTER.match(text)
    if not m:
        return
    fm = m.group(1)
    if re.search(r"^version:", fm, re.M):
        new = re.sub(r"^version:.*$", f"version: {version}", fm, flags=re.M)
    elif version:
        new = fm + f"\nversion: {version}"
    else:
        return
    path.write_text(text.replace(m.group(1), new, 1), "utf-8")


def cmd_mark(args) -> int:
    state = load_state()
    ids = args.ids
    if args.all_ok:
        en_ids, _ = all_ids()
        ids = [i for i in en_ids if analyze(i, state).status in ("ok", "review")]
    rc = 0
    for i in ids:
        a = analyze(i, state)
        if a.status in ("missing", "orphan"):
            print(f"跳过 {i}：{STATUS_LABEL[a.status]}", file=sys.stderr)
            rc = 1
            continue
        if a.status == "outdated" and not args.force:
            blockers = [r for r in a.reasons if not r.startswith("version")]
            if blockers:
                print(f"跳过 {i}：{'；'.join(blockers)}（确认无误可加 --force）", file=sys.stderr)
                rc = 1
                continue
        p = zh_path(i)
        p.write_text(annotate_terms(p.read_text("utf-8")), "utf-8")
        set_version(p, a.en_version)
        state["docs"][i] = {"source_commit": a.en_commit}
        print(f"已标记 {i} → {(a.en_commit or '')[:10]}")
    save_state(state)
    return rc


def cmd_check(args) -> int:
    state = load_state()
    en_ids, _ = all_ids()
    bad = [a for a in (analyze(i, state) for i in en_ids) if a.status == "outdated"]
    for a in bad:
        print(f"{a.id}: {'；'.join(a.reasons)}")
    return 1 if bad else 0


def cmd_report(args) -> int:
    state = load_state()
    rng = f"{args.from_rev}..{args.to_rev}"
    changed = git("diff", "--name-status", "-M", rng, "--", EN_DIR).strip().splitlines()
    docs: Dict[str, str] = {}
    snippets: List[str] = []
    for line in changed:
        parts = line.split("\t")
        kind, path = parts[0], parts[-1]
        if path.endswith(".mdx"):
            docs[doc_id(ROOT / path, ROOT / EN_DIR)] = kind
            if kind.startswith("R"):
                docs[doc_id(ROOT / parts[1], ROOT / EN_DIR)] = "D"
        else:
            snippets.append(f"{kind} {path}")

    out = [
        f"## 上游英文文档变更 `{git('rev-parse', '--short', args.from_rev).strip()}..{git('rev-parse', '--short', args.to_rev).strip()}`",
        "",
    ]
    commits = git("log", "--format=- %h %s", rng, "--", EN_DIR).strip()
    if not docs and not snippets:
        out.append("本次上游更新没有改动英文文档，无需翻译。")
    else:
        kind_label = {"A": "新增", "M": "修改", "D": "删除"}
        out.append("| 文档 | 英文变更 | 中文状态 |")
        out.append("| --- | --- | --- |")
        details: List[str] = []
        for i, kind in sorted(docs.items()):
            label = kind_label.get(kind[0], "重命名")
            if kind == "D":
                zh_exists = zh_path(i).exists()
                out.append(f"| `{i}` | {label} | {'译文仍存在，可考虑删除' if zh_exists else '-'} |")
                continue
            a = analyze(i, state)
            out.append(f"| `{i}` | {label} | {STATUS_LABEL[a.status]} {'；'.join(a.reasons)} |")
            diff = git("diff", "--no-color", rng, "--", rel(en_path(i)))
            dl = diff.splitlines()
            if len(dl) > args.max_diff:
                dl = dl[: args.max_diff] + [f"... 截断，完整 diff：git diff {rng} -- {rel(en_path(i))}"]
            details += [
                f"<details><summary><code>{i}</code> · {label}</summary>",
                "",
                "**需要处理的位置**",
                "",
                render_detail(a),
                "**英文 diff**",
                "",
                "```diff",
                *dl,
                "```",
                "</details>",
                "",
            ]
        out += ["", *details]
        if snippets:
            out += ["", "<details><summary>代码示例/资源文件变更（译文通过 /docs/... 引用，通常无需处理）</summary>", "", *[f"- `{s}`" for s in snippets], "", "</details>"]
        if commits:
            out += ["", "<details><summary>相关上游提交</summary>", "", commits, "", "</details>"]
    text = "\n".join(out) + "\n"
    if len(text) > args.max_chars:
        text = text[: args.max_chars] + "\n\n…（报告过长已截断，请在本地运行 `zh_sync.py report` 查看完整内容）\n"
    if args.output:
        Path(args.output).write_text(text, "utf-8")
    else:
        print(text)
    return 0


# ---------------------------------------------------------------------------
# Term footnotes: the first occurrence of each key term on a page gets a
# superscript link to the glossary (website/i18n/zh-Hans/TERMINOLOGY.md).
# prepare_upstream_pr.sh rewrites the fork URL to upstream's.

TERMS_URL = "https://github.com/yang-lile/riverpod/blob/master/website/i18n/zh-Hans/TERMINOLOGY.md"
# (Chinese term, English term, heading anchor in TERMINOLOGY.md)
TERMS = [
    ("提供者程序", "provider", "provider--提供者程序"),
    ("通知者程序", "notifier", "notifier--通知者程序"),
    ("释放", "dispose", "dispose--释放"),
    ("突变", "mutation", "mutation--突变"),
]
TERM_MARK = re.compile(r'<sup><a href="[^"]*TERMINOLOGY\.md#[^"]*"[^>]*>注</a></sup>')
# spans a footnote must not be placed inside
PROTECTED = re.compile(r"`[^`]*`|<[^>]*>|\[[^\]]*\]\([^)]*\)|\[[^\]]*\]|\{[^}]*\}|https?://\S+|\*\*[^*]*\*\*")


def term_mark(en: str, anchor: str) -> str:
    return f'<sup><a href="{TERMS_URL}#{anchor}" title="译名说明：{en}">注</a></sup>'


def annotatable_lines(lines: List[str]) -> List[int]:
    """Chinese prose lines: not frontmatter, comments, code, imports,
    headings, admonition markers, link definitions or multi-line JSX."""
    out: List[int] = []
    i, n = 0, len(lines)
    if lines and lines[0].strip() == "---":
        i = 1
        while i < n and lines[i].strip() != "---":
            i += 1
        i += 1
    while i < n:
        line, s = lines[i], lines[i].strip()
        m = FENCE.match(line)
        if m:
            j = i + 1
            while j < n and not lines[j].strip().startswith(m.group(2)):
                j += 1
            i = j + 1
            continue
        if s.startswith("<!--"):
            while i < n and "-->" not in lines[i]:
                i += 1
            i += 1
            continue
        if re.match(r"^\s*<[A-Za-z][\w.]*", line) and not s.endswith(">"):
            i = jsx_block_end(lines, i) + 1
            continue
        if (re.match(r"^(import|export|const)\s", line) or HEADING.match(line) or line.startswith("# ")
                or s.startswith(":::") or re.match(r"^\s*\[[^\]]+\]:\s", line) or JSX_LINE.match(line)):
            i += 1
            continue
        if CJK.search(line):
            out.append(i)
        i += 1
    return out


def annotate_terms(text: str) -> str:
    text = TERM_MARK.sub("", text)
    lines = text.split("\n")
    candidates = annotatable_lines(lines)
    for zh, en, anchor in TERMS:
        for k in candidates:
            line = lines[k]
            masked = PROTECTED.sub(lambda m: "\0" * len(m.group()), line)
            pos = masked.find(zh)
            if pos < 0:
                continue
            end = pos + len(zh)
            # keep a directly following "（English）" together with the term
            par = re.match(r"（[ -~]+）", masked[end:])
            if par:
                end += par.end()
            lines[k] = line[:end] + term_mark(en, anchor) + line[end:]
            break
    return "\n".join(lines)


def cmd_terms(args) -> int:
    en_ids, _ = all_ids()
    ids = args.ids or [i for i in en_ids if zh_path(i).exists()]
    changed = 0
    for i in ids:
        p = zh_path(i)
        old = p.read_text("utf-8")
        new = annotate_terms(old)
        if new != old:
            changed += 1
            if not args.check:
                p.write_text(new, "utf-8")
            print(f"{'需更新' if args.check else '已更新'} {i}")
    if args.check:
        return 1 if changed else 0
    print(f"术语角标：{changed} 篇有改动")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("status", help="所有文档的翻译状态")
    s.add_argument("--markdown", help="写入 Markdown 文件（如 zh-sync/STATUS.md）")
    s.add_argument("--all", action="store_true", help="终端输出也包含已同步的文档")
    s.add_argument("--strict", action="store_true", help="有未同步文档时返回 1")
    s.set_defaults(fn=cmd_status)

    s = sub.add_parser("show", help="某篇文档需要处理的段落")
    s.add_argument("id", help="文档 id，如 concepts2/providers")
    s.set_defaults(fn=cmd_show)

    s = sub.add_parser("diff", help="英文自上次同步以来的 git diff")
    s.add_argument("id")
    s.add_argument("--since", help="起点 commit（默认取 state.json 的记录）")
    s.set_defaults(fn=cmd_diff)

    s = sub.add_parser("mark", help="把文档标记为已与当前英文同步")
    s.add_argument("ids", nargs="*")
    s.add_argument("--all-ok", action="store_true", help="标记所有比对一致的文档")
    s.add_argument("--force", action="store_true", help="忽略比对问题强制标记")
    s.set_defaults(fn=cmd_mark)

    s = sub.add_parser("ui", help="列出疑似未翻译的界面文案（Docusaurus JSON）")
    s.add_argument("--strict", action="store_true")
    s.set_defaults(fn=cmd_ui)

    s = sub.add_parser("terms", help="在每篇译文中术语首次出现处加上指向术语对照的角标（mark 时自动运行）")
    s.add_argument("ids", nargs="*", help="文档 id，默认全部")
    s.add_argument("--check", action="store_true", help="只检查，有需更新时返回 1")
    s.set_defaults(fn=cmd_terms)

    s = sub.add_parser("check", help="有需更新的已翻译文档时返回 1")
    s.set_defaults(fn=cmd_check)

    s = sub.add_parser("report", help="某个提交区间内英文文档的变更报告（Markdown）")
    s.add_argument("--from", dest="from_rev", required=True)
    s.add_argument("--to", dest="to_rev", default="HEAD")
    s.add_argument("--output", "-o")
    s.add_argument("--max-diff", type=int, default=150, help="每篇 diff 最多行数")
    s.add_argument("--max-chars", type=int, default=60000, help="报告最大字符数（PR 正文上限 65536）")
    s.set_defaults(fn=cmd_report)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
