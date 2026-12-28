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
  backlog                            Markdown list of every doc that is not in sync (for the sync PR)
  check [--changed-from REV]         Exit 1 if translated docs have issues (for CI)
  snip ID...                         Copy snippets with English comments next to the translation
  terms [ID...]                      Refresh the glossary footnotes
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
    breaks: List[int] = field(default_factory=list)  # thematic breaks (---, ***, ___)
    hidden_breaks: List[int] = field(default_factory=list)  # thematic break inside <!--- -->


FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})")
# a thematic break (horizontal rule) is structure, not prose: keep it as is,
# never inside <!--- -->, where "<!---" + "---" turns into a setext heading
THEMATIC_BREAK = re.compile(r"^ {0,3}((-\s*){3,}|(\*\s*){3,}|(_\s*){3,})$")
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
                if any(THEMATIC_BREAK.match(x) for x in inner.split("\n")):
                    p.hidden_breaks.append(ln)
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

        if THEMATIC_BREAK.match(line):
            p.breaks.append(ln)
        elif re.match(r"^\s*\[[^\]]+\]:\s*\S", line):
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


# --------------------------------------------------------------------------
# code comments (inline code blocks and imported snippet files)

# comment lines that are directives, not prose: kept verbatim and compared as code
DIRECTIVE = re.compile(r"^\s*(//\s*(\{@template\b|\{@endtemplate\}|ignore\b|ignore_for_file\b|coverage:|dart format (off|on)\b|highlight-(next-line|start|end)\b|#(region|endregion))|/\*\s*(SNIPPET\s+(START|END)|highlight-(next-line|start|end))\s*\*/)")
COMMENT_START = re.compile(r"//|/\*")


def _string_mask(line: str) -> List[bool]:
    """True for characters inside a '...' / "..." string literal (approximate)."""
    mask, quote, i = [], None, 0
    while i < len(line):
        c = line[i]
        if quote:
            mask.append(True)
            if c == "\\" and i + 1 < len(line):
                mask.append(True)
                i += 2
                continue
            if c == quote:
                quote = None
        else:
            mask.append(False)
            if c in "'\"":
                quote = c
                mask[-1] = True
        i += 1
    return mask


def split_comments(lines: List[str]) -> Tuple[List[str], List[Tuple[int, str]]]:
    """Split source lines into (code lines with comments removed, comments).
    Comment-only lines are dropped from the code; directives stay code.
    Comments are (0-based line index, text without the // or /* */ markers)."""
    code: List[str] = []
    comments: List[Tuple[int, str]] = []
    in_block = False
    for n, line in enumerate(lines):
        if DIRECTIVE.match(line):
            code.append(line.rstrip())
            continue
        rest, out = line, ""
        while rest:
            if in_block:
                end = rest.find("*/")
                text = rest if end < 0 else rest[:end]
                text = re.sub(r"^\s*\*(?!/)", "", text).strip()
                if text:
                    comments.append((n, text))
                if end < 0:
                    rest = ""
                else:
                    in_block = False
                    rest = rest[end + 2 :]
                continue
            mask = _string_mask(rest)
            # a comment starts at the beginning of the line or after whitespace
            # (so the "//" of "https://..." in YAML or prose is not one)
            m = next((m for m in COMMENT_START.finditer(rest)
                      if not mask[m.start()] and (m.start() == 0 or rest[m.start() - 1] in " \t")), None)
            if not m:
                out += rest
                break
            out += rest[: m.start()]
            if m.group() == "//":
                text = re.sub(r"^/+\s?", "", rest[m.start():]).strip()
                if text:
                    comments.append((n, text))
                break
            in_block = True
            rest = rest[m.end():]
        if out.strip():
            code.append(out.rstrip())
    return code, comments


NOTE_LABEL = re.compile(
    r"(optional|alternatively|or|note|e\.g\.|for example|before|after|instead|otherwise)\s*:\s*\S",
    re.I,
)


def is_prose_comment(text: str) -> bool:
    """English prose that a reader should get in Chinese, as opposed to
    commented-out code, a bare identifier or a URL."""
    if CJK.search(text):
        return False
    words = re.findall(r"[A-Za-z]{2,}", text)
    if len(words) < 2:
        return False
    s = text.strip()
    if NOTE_LABEL.match(s):
        return True  # "optional: state = ...;" — the label is prose even if code follows
    if re.search(r"(;|\{|\}|\(\)|=>)\s*$", s) or re.match(r"^(final|const|var|return|await|class|import|@\w+)\b", s):
        return False
    if re.search(r"\w\(.*\)\s*[,;]?\s*$", s) and not re.search(r"[.!?。]\s*$", s):
        return False  # commented-out call, e.g. "options: const StorageOptions(...),"
    if re.fullmatch(r"\S*https?://\S+", s):
        return False
    return True


def untranslated_comments(lines: List[str], keep: set) -> List[Tuple[int, str]]:
    _, comments = split_comments(lines)
    return [(n, c) for n, c in comments if is_prose_comment(c) and norm(c) not in keep]


def shown_lines(text: str) -> List[str]:
    """Lines of a snippet file that the site displays: between
    /* SNIPPET START */ and /* SNIPPET END */ when present (see trimSnippet)."""
    lines = text.split("\n")
    start = next((k for k, l in enumerate(lines) if "/* SNIPPET START */" in l), -1)
    end = next((k for k, l in enumerate(lines) if "/* SNIPPET END */" in l), len(lines))
    return [""] * (start + 1) + lines[start + 1 : end]


def snippet_comments_left(f: Path, keep: set) -> List[Tuple[int, str]]:
    return untranslated_comments(shown_lines(f.read_text("utf-8")), keep)


def code_key(block: str) -> Tuple[str, str]:
    """(fence info, code) with indentation and comments removed, so a
    translated code comment or a re-indented block still matches."""
    lines = block.split("\n")
    info = lines[0].strip().lstrip("`~").strip()
    code, _ = split_comments(lines[1:-1])
    return info, "\n".join(x.strip() for x in code if x.strip())


# --------------------------------------------------------------------------
# imported snippets: website/docs/<dir>/<name>.dart or <dir>/<name>/index.ts(x)
# (whose raw-loader imports are the snippet files). A zh-Hans copy lives at the
# mirrored path under ZH_DIR and is imported with the same relative path as
# the English doc uses; otherwise the translation imports /docs/... directly.

SNIPPET_EXT = (".dart", ".ts", ".tsx", ".js", ".yaml", ".sh", ".json")


def resolve_module(target: Path) -> Optional[Path]:
    for cand in (target, *(target.with_name(target.name + x) for x in (".ts", ".tsx", ".js")),
                 target / "index.ts", target / "index.tsx", target / "index.js"):
        if cand.is_file():
            return cand
    return None


def snippet_files(module: Path) -> List[Path]:
    """The module itself plus, for an index.ts(x), the files it raw-loads."""
    if module.suffix not in (".ts", ".tsx", ".js"):
        return [module]
    files = [module]
    for m in re.findall(r"""raw-loader!(\.{1,2}/[^"']+)""", module.read_text("utf-8")):
        f = (module.parent / m).resolve()
        if f.is_file():
            files.append(f)
    return files


def doc_snippets(i: str, translated: bool) -> List[Tuple[str, Path, Path]]:
    """(import target as written, resolved module path, English counterpart)
    for every local snippet import of a doc."""
    path = zh_path(i) if translated else en_path(i)
    if not path.exists():
        return []
    base_dir = (ROOT / (ZH_DIR if translated else EN_DIR) / i).parent
    out = []
    for _, stmt in parse(path.read_text("utf-8"), translated=translated).imports:
        m = IMPORT_FROM.search(stmt)
        if not m:
            continue
        target = (m.group(1) or m.group(2)).rsplit("!", 1)[-1]
        if target.startswith("@site/"):
            target = "/" + target[len("@site/") :]
        if target.startswith("/docs/"):
            module = resolve_module(ROOT / "website" / target.lstrip("/"))
        elif target.startswith("."):
            module = resolve_module((base_dir / target).resolve())
        else:
            continue
        if not module:
            continue
        r = module.resolve().relative_to(ROOT.resolve()).as_posix()
        if r.startswith(ZH_DIR + "/"):
            en = ROOT / EN_DIR / r[len(ZH_DIR) + 1 :]
        elif r.startswith(EN_DIR + "/"):
            en = ROOT / r
        else:
            continue
        out.append((target, ROOT / r, en))
    return out


def en_sources(i: str) -> List[Path]:
    """The English doc and every snippet file it imports (for commit tracking)."""
    files = [en_path(i)]
    for _, module, _ in doc_snippets(i, translated=False):
        files += snippet_files(module)
    return sorted(set(files))


def check_snippets(i: str, keep: set) -> List[str]:
    issues: List[str] = []
    for target, module, en_module in doc_snippets(i, translated=True):
        is_copy = rel(module).startswith(ZH_DIR + "/")
        if not is_copy:
            n = sum(len(snippet_comments_left(f, keep)) for f in snippet_files(module))
            if n:
                issues.append(f"代码片段 `{target}` 有 {n} 行英文注释，需要中文副本：运行 `zh_sync.py snip {i}` 后翻译注释")
            continue
        if not en_module.exists():
            issues.append(f"代码片段副本 `{rel(module)}` 对应的英文文件已不存在")
            continue
        en_files = {f.relative_to(en_module.parent): f for f in snippet_files(en_module)}
        zh_files = {f.relative_to(module.parent): f for f in snippet_files(module)}
        for name in sorted(set(en_files) | set(zh_files), key=str):
            ef, zf = en_files.get(name), zh_files.get(name)
            if not zf:
                issues.append(f"代码片段副本缺少文件 `{rel(module.parent / name)}`（英文 `{rel(ef)}`）")
                continue
            if not ef:
                issues.append(f"代码片段副本多余文件 `{rel(zf)}`（英文已删除？）")
                continue
            e_code, _ = split_comments(ef.read_text("utf-8").split("\n"))
            z_lines = zf.read_text("utf-8").split("\n")
            z_code, _ = split_comments(z_lines)
            if e_code != z_code:
                diff = next((k for k, (a, b) in enumerate(zip(e_code, z_code)) if a != b), min(len(e_code), len(z_code)))
                issues.append(f"代码片段副本 `{rel(zf)}` 去掉注释后与英文 `{rel(ef)}` 不一致（第 {diff + 1} 行代码起），"
                              "英文代码改了的话请把改动同步到副本")
            left = snippet_comments_left(zf, keep)
            if left:
                issues.append(f"代码片段副本 `{rel(zf)}` 还有 {len(left)} 行英文注释未翻译（第 {left[0][0] + 1} 行：{left[0][1][:60]}）")
    return issues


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
    comments_left: int = 0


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
    sources = [rel(p) for p in en_sources(i)]
    a.en_commit = git("log", "-1", "--format=%H", "--", *sources, check=False).strip() or None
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
    # compare the tag skeleton only: text between tags (<td>Before</td>) is translatable
    skel = lambda s: re.sub(r'\b(label|title)="[^"]*"', r'\1=""', re.sub(r">[^<>{}]*<", "><", s))
    zh_jsx = [skel(t) for _, t in zh_p.jsx]
    for ln, t in en_p.jsx:
        if skel(t) in zh_jsx:
            zh_jsx.remove(skel(t))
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
    for ln in zh_p.hidden_breaks:
        a.structure.append(f"译文第 {ln} 行的 <!--- 注释里有分割线（---）：分割线不要放进注释，原样保留在正文里（否则会渲染成标题和多余的 -->）")
    if len(en_p.breaks) != len(zh_p.breaks):
        a.structure.append(f"分割线（---）数量与英文不一致：英文 {len(en_p.breaks)}，译文 {len(zh_p.breaks)}")
    if [t for _, t in en_p.admonitions] != [t for _, t in zh_p.admonitions]:
        a.structure.append("提示块（:::）的数量或类型与英文不一致")

    keep = set(state.get("code_comment_keep_english", []))
    for ln, c in zh_p.code:
        if c.startswith("```js-top"):
            continue
        left = untranslated_comments(c.split("\n")[1:-1], keep)
        if left:
            a.comments_left += len(left)
            a.structure.append(f"译文第 {ln} 行的代码块还有 {len(left)} 行英文注释未翻译（{left[0][1][:60]}）")
    # fenced code blocks nested in multi-line components (e.g. <Legend items={[...]} />),
    # which parse() skips as a whole
    seen = {ln for ln, _ in zh_p.code}
    zh_text = zh.read_text("utf-8")
    for m in re.finditer(r"^([ \t]*)(`{3,})[^\n]*\n(.*?)^\1\2[ \t]*$", zh_text, re.S | re.M):
        ln = zh_text[: m.start()].count("\n") + 1
        if ln in seen or zh_text[: m.start()].count("<!---") > zh_text[: m.start()].count("-->"):
            continue
        left = untranslated_comments(m.group(3).split("\n"), keep)
        if left:
            a.structure.append(f"译文第 {ln} 行（组件内）的代码块还有 {len(left)} 行英文注释未翻译（{left[0][1][:60]}）")
    # code passed inline to components: <AutoSnippet raw={`...`} />, <Legend code={`...`} />
    inline = re.compile(r"=\{\s*`(.*?)`\s*\}", re.S)
    en_inline = [split_comments(m.group(1).split("\n"))[0] for m in inline.finditer(en.read_text("utf-8"))]
    zh_inline = [split_comments(m.group(1).split("\n"))[0] for m in inline.finditer(zh.read_text("utf-8"))]
    norm_code = lambda c: [x.strip() for x in c if x.strip()]
    if [norm_code(c) for c in en_inline] != [norm_code(c) for c in zh_inline]:
        a.structure.append("组件内联代码（`={`...`}`）去掉注释后与英文不一致（数量、顺序或代码有差异）")
    for m in inline.finditer(zh.read_text("utf-8")):
        if re.search(r"(?<!\\)`", m.group(1)):
            ln = zh.read_text("utf-8")[: m.start()].count("\n") + 1
            a.structure.append(f"译文第 {ln} 行组件内联代码里出现了未转义的反引号（会提前结束模板字符串），注释里的 API 名不要加反引号")
        left = untranslated_comments(m.group(1).split("\n"), keep)
        if left:
            ln = zh.read_text("utf-8")[: m.start()].count("\n") + 1
            a.structure.append(f"译文第 {ln} 行组件内联代码还有 {len(left)} 行英文注释未翻译（{left[0][1][:60]}）")
    a.structure += check_snippets(i, keep)

    a.synced_commit = state["docs"].get(i, {}).get("source_commit")
    if a.synced_commit and a.en_commit and a.synced_commit != a.en_commit:
        out = git("rev-list", "--count", f"{a.synced_commit}..{a.en_commit}", "--", *sources, check=False)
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


def cmd_backlog(args) -> int:
    """Everything that is not in sync right now, whatever commit caused it.
    The sync PR only reports the English changes of its own range; work left
    over from an earlier, already merged sync PR is listed here so that it keeps
    showing up until it is done."""
    state = load_state()
    en_ids, orphans = all_ids()
    todo = [a for a in (analyze(i, state) for i in en_ids + orphans) if a.status != "ok"]
    print("## 合并后仍未同步的文档（全部欠账）\n")
    if not todo:
        print("没有欠账：合并本 PR 后所有译文都与英文同步。")
        return 0
    print(
        f"合并本 PR 后，共有 {len(todo)} 篇文档未与英文同步，**包括以前的同步 PR 留下、至今没处理的**。"
        "用 `python3 zh-sync/zh_sync.py show <文档 id>` 查看要改的段落；"
        "“🔍 待确认”表示译文已经对上，只需 `mark`。\n"
    )
    print("| 文档 | 状态 | 说明 | 英文最近改动 |")
    print("| --- | --- | --- | --- |")
    for a in todo:
        when = ""
        if a.en_commit:
            when = git("log", "-1", "--format=%cs %h", a.en_commit, check=False).strip()
        print(f"| `{a.id}` | {STATUS_LABEL[a.status]} | {'；'.join(a.reasons)} | {when} |")
    return 0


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
                         base, "HEAD", "--", *[rel(p) for p in en_sources(args.id)]))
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
        p.write_text(refresh_derived(p.read_text("utf-8")), "utf-8")
        set_version(p, a.en_version)
        state["docs"][i] = {"source_commit": a.en_commit}
        print(f"已标记 {i} → {(a.en_commit or '')[:10]}")
    save_state(state)
    return rc


def changed_docs(rev: str) -> List[str]:
    """zh-Hans docs touched since `rev`: changed .mdx files, plus docs that
    import a changed snippet copy."""
    files = [ROOT / f for f in git("diff", "--name-only", rev, "HEAD", "--", ZH_DIR).split()]
    en_ids, _ = all_ids()
    ids = {doc_id(f, ROOT / ZH_DIR) for f in files if f.suffix == ".mdx"}
    copies = {f.resolve() for f in files if f.suffix != ".mdx"}
    if copies:
        for i in en_ids:
            for _, module, _ in doc_snippets(i, translated=True):
                if any(f.resolve() in copies for f in snippet_files(module)):
                    ids.add(i)
    return sorted(i for i in ids if i in en_ids)


def cmd_check(args) -> int:
    """Without --changed-from: exit 1 if any translated doc is outdated.
    With --changed-from REV (CI): only docs whose translation changed since REV
    must be complete (status ok: fully translated incl. code comments, marked,
    term footnotes up to date); the others are reported but do not fail."""
    state = load_state()
    en_ids, _ = all_ids()
    if not args.changed_from:
        bad = [a for a in (analyze(i, state) for i in en_ids) if a.status == "outdated"]
        for a in bad:
            print(f"{a.id}: {'；'.join(a.reasons)}")
        return 1 if bad else 0
    ids = changed_docs(args.changed_from)
    if not ids:
        print("本次没有改动译文。")
        return 0
    rc = 0
    for i in ids:
        a = analyze(i, state)
        text = zh_path(i).read_text("utf-8") if zh_path(i).exists() else ""
        problems = list(a.reasons) if a.status != "ok" else []
        if text and refresh_derived(text) != text:
            problems.append("术语角标或摘要（description）不是最新的（运行 zh_sync.py terms）")
        if problems:
            rc = 1
            print(f"::error title=zh-Hans {i}::{STATUS_LABEL[a.status]}：{'；'.join(problems)}")
            print(render_detail(a))
        else:
            print(f"✅ {i}")
    return rc


def cmd_snip(args) -> int:
    """Create zh-Hans copies of the snippets a doc imports that contain English
    comments, and point the translation's imports at them (same relative path
    as the English doc). Existing copies are never overwritten."""
    state = load_state()
    keep = set(state.get("code_comment_keep_english", []))
    rc = 0
    for i in args.ids:
        zh = zh_path(i)
        if not zh.exists():
            print(f"跳过 {i}：尚未翻译", file=sys.stderr)
            rc = 1
            continue
        text = zh.read_text("utf-8")
        for target, module, en_module in doc_snippets(i, translated=True):
            if rel(module).startswith(ZH_DIR + "/"):
                continue  # already a copy
            files = snippet_files(module)
            if not any(snippet_comments_left(f, keep) for f in files):
                continue
            for f in files:
                dst = ROOT / ZH_DIR / rel(f)[len(EN_DIR) + 1 :]
                if not dst.exists():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_text(f.read_text("utf-8"), "utf-8")
                    print(f"  复制 {rel(f)} → {rel(dst)}")
            # point the import at the copy, relative to the translation
            copy = ROOT / ZH_DIR / rel(module)[len(EN_DIR) + 1 :]
            if module.name.startswith("index.") and not target.endswith(module.name):
                copy = copy.parent
            relative = os.path.relpath(copy, zh.parent).replace(os.sep, "/")
            if not relative.startswith("."):
                relative = "./" + relative
            for _, stmt in parse(text, True).imports:
                m = IMPORT_FROM.search(stmt)
                spec = m and (m.group(1) or m.group(2))
                if spec and spec.rsplit("!", 1)[-1] == target:
                    loader = spec[: len(spec) - len(target)]
                    text = text.replace(stmt, stmt.replace(spec, loader + relative), 1)
        zh.write_text(text, "utf-8")
        print(f"{i}：已建立片段副本，接下来翻译副本和代码块里的注释，用 show 检查")
    return rc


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
# Points at upstream (it has TERMINOLOGY.md since #5026), so the translation is
# byte-identical on both sides and squash-merged PRs do not conflict on sync.

TERMS_URL = "https://github.com/rrousselGit/riverpod/blob/master/website/i18n/zh-Hans/TERMINOLOGY.md"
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


DESCRIPTION_MAX = 120


def doc_title(i: str) -> str:
    """Title a <Link documentID=... /> renders: the translation's, else English."""
    for path in (zh_path(i), en_path(i)):
        if path.exists():
            title = split_frontmatter(path.read_text("utf-8"))[0].get("title")
            if title:
                return title
    return i


def plain_text(line: str) -> str:
    """Markdown/JSX line -> plain text for <meta name="description">."""
    t = TERM_MARK.sub("", line)
    t = re.sub(r'<Link\s+documentID="([^"]+)"\s*/>', lambda m: doc_title(m.group(1)), t)
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", t)  # [text](url)
    t = re.sub(r"\[([^\]]*)\]\[[^\]]*\]", r"\1", t)  # [text][ref]
    t = re.sub(r"\[([^\]]+)\](?![(:])", r"\1", t)  # [ref]
    t = re.sub(r"<[^>]*>", "", t)
    t = re.sub(r"[`*_]", "", t)
    t = re.sub(r"^\s*(?:[-*+]|\d+\.|>)\s+", "", t)  # list item / quote
    return t.strip()


def make_description(text: str) -> str:
    """First Chinese paragraph of a translation, as plain text. Docusaurus
    would otherwise use the first body line, which in our format is the
    `<!---` of the English original."""
    lines = text.split("\n")
    cand = annotatable_lines(lines)
    if not cand:
        return ""
    para = [cand[0]]
    while para[-1] + 1 in cand and lines[para[-1] + 1].strip():
        para.append(para[-1] + 1)
    desc = "".join(plain_text(lines[k]) for k in para)
    desc = re.sub(r"\s+", " ", desc).strip()
    cjk = r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]"
    desc = re.sub(rf"(?<={cjk}) (?={cjk})", "", desc)  # spaces left around removed tags
    if len(desc) > DESCRIPTION_MAX:
        cut = desc[:DESCRIPTION_MAX]
        end = max(cut.rfind(c) for c in "。！？；")
        desc = cut[: end + 1] if end >= DESCRIPTION_MAX // 3 else cut.rstrip("，、：") + "……"
    return desc


def with_description(text: str) -> str:
    """Set (or refresh) the frontmatter `description` from the first Chinese
    paragraph. English docs have none; this only affects the page excerpt."""
    m = FRONTMATTER.match(text)
    desc = make_description(text)
    if not m or not desc:
        return text
    value = '"' + desc.replace("\\", "\\\\").replace('"', '\\"') + '"'
    fm = m.group(1)
    if re.search(r"^description:", fm, re.M):
        new = re.sub(r"^description:.*$", lambda _: f"description: {value}", fm, flags=re.M)
    else:
        new = fm + f"\ndescription: {value}"
    return text[: m.start(1)] + new + text[m.end(1):]


def refresh_derived(text: str) -> str:
    """Everything generated from the translation itself: term footnotes and
    the page description."""
    return with_description(annotate_terms(text))


def cmd_terms(args) -> int:
    en_ids, _ = all_ids()
    ids = args.ids or [i for i in en_ids if zh_path(i).exists()]
    changed = 0
    for i in ids:
        p = zh_path(i)
        old = p.read_text("utf-8")
        new = refresh_derived(old)
        if new != old:
            changed += 1
            if not args.check:
                p.write_text(new, "utf-8")
            print(f"{'需更新' if args.check else '已更新'} {i}")
    if args.check:
        return 1 if changed else 0
    print(f"术语角标和摘要（description）：{changed} 篇有改动")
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
    s.add_argument("--changed-from", help="（CI）只要求自该提交以来改动过的译文完整无误")
    s.set_defaults(fn=cmd_check)

    s = sub.add_parser("backlog", help="所有未同步文档的清单（Markdown，同步 PR 正文用）")
    s.set_defaults(fn=cmd_backlog)

    s = sub.add_parser("snip", help="为文档引用的、含英文注释的代码片段建立中文副本，并改用相对路径 import")
    s.add_argument("ids", nargs="+")
    s.set_defaults(fn=cmd_snip)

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
