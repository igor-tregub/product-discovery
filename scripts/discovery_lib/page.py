"""Turn part 1 of a finished `summary.md` into a page for people who never open the run folder.

The argument is copied as written. Two things change, because neither works outside the folder:
evidence ids become numbers with a source list, and the tree diagram becomes a list. The source
list names a record's type, date, speaker role and link, and nothing else: no excerpt, account,
file name or row reference.
"""
from __future__ import annotations
import re

from . import summary
from .render import _label
from .validate import graph_prefix

PART_2 = "## Part 2 — How this conclusion was reached"
SOURCE_TYPES = {
    "jira": "Jira issue", "confluence": "Confluence page", "gdrive": "Google Drive file",
    "productboard": "ProductBoard note", "gong": "Gong call", "hubspot": "HubSpot record",
    "web": "Web page", "local": "Supplied file", "mcp": "Connected tool",
}
NO_LINK = "no online original"

_EVIDENCE_ID = re.compile(r"\bEV-[0-9]+\b")
_BRACKETED_NUMBERS = re.compile(r"\((\[\d+\](?:, \[\d+\])*)\)")
# Generated sentinels, and any note the author left for themselves. Neither is for the reader.
_COMMENT = re.compile(r"<!--.*?-->", re.S)
# Several records cited as one span: numbering only the ends would point at unrelated sources. A
# bare number counts only where it cannot be prose, as in "EV-16/29" or "(EV-16, 29)".
_RANGE = re.compile(r"\bEV-[0-9]+(?:\s*(?:–|—|-|\.\.+|…|\bto\b|\bthrough\b)\s*EV-[0-9]+"
                    r"|[–—/-][0-9]+\b(?!%)|(?:, [0-9]+)+(?=\)))")
_MERMAID = re.compile(r"```mermaid\n.*?\n```", re.S)
# Characters that would end a Markdown link or a table cell early.
_URL_ESCAPES = ((" ", "%20"), ("(", "%28"), (")", "%29"), ("|", "%7C"), ("<", "%3C"), (">", "%3E"))


class UnknownCitation(ValueError):
    """The summary cites ids the ledger does not hold, so the page would point at nothing."""

    def __init__(self, ids):
        super().__init__(f"cited, but not in evidence.json: {', '.join(ids)}")
        self.ids = list(ids)


class CitedRange(ValueError):
    """The summary cites a span of ids, so the page cannot say which records it means."""

    def __init__(self, spans):
        super().__init__(f"cited as a range: {'; '.join(spans)}")
        self.spans = list(spans)


def ranges(text: str) -> list:
    return [m.group() for m in _RANGE.finditer(text)]


def title_for(slug: str) -> str:
    words = slug.replace("-", " ").strip()
    return f"Product discovery: {words[:1].upper()}{words[1:]}"


def tree_list(tree) -> list:
    """The tree as an indented list. Every node appears once, whatever its parent says."""
    outcome = tree.get("outcome") or {}
    opportunities = tree.get("opportunities") or []
    solutions = tree.get("solutions") or []
    root = outcome.get("id", "OUT-1")
    lines = [f'- **{root}** — {_label(outcome, "statement")}']
    seen = set()

    def solution_line(s, depth):
        return f'{"  " * depth}- **{s.get("id")}** — {_label(s, "summary")}'

    def walk(o, depth):
        oid = o.get("id")
        if oid in seen:
            return
        seen.add(oid)
        lines.append(f'{"  " * depth}- **{oid}** — {graph_prefix(o)}{_label(o, "need")}')
        lines.extend(solution_line(s, depth + 1) for s in solutions
                     if s.get("opportunity") == oid)
        for child in opportunities:
            if child.get("parent") == oid:
                walk(child, depth + 1)

    for o in opportunities:
        if o.get("parent", root) == root:
            walk(o, 1)
    # A missing parent or a loop must not make a node disappear from the page.
    for o in opportunities:
        walk(o, 1)
    lines.extend(solution_line(s, 1) for s in solutions if s.get("opportunity") not in seen)
    return lines


def number_citations(text: str) -> tuple:
    """The text with each evidence id as `[n]`, and the ids in order of first appearance."""
    ids = []

    def number(match):
        if match.group() not in ids:
            ids.append(match.group())
        return f"[{ids.index(match.group()) + 1}]"

    return _BRACKETED_NUMBERS.sub(r"\1", _EVIDENCE_ID.sub(number, text)), ids


def link(url) -> str:
    if not isinstance(url, str) or not re.match(r"https?://", url, re.I):
        return NO_LINK
    for char, escaped in _URL_ESCAPES:
        url = url.replace(char, escaped)
    return f"[Open]({url})"


def _cell(value) -> str:
    return " ".join(str(value).split()).replace("|", "\\|")


def source_rows(ids, ledger) -> list:
    records = {r.get("id"): r for r in (ledger or {}).get("records") or [] if isinstance(r, dict)}
    unknown = [i for i in ids if i not in records]
    if unknown:
        raise UnknownCitation(unknown)
    rows = ["| | Type | Date | Who | Link |", "|---|---|---|---|---|"]
    for n, evidence_id in enumerate(ids, start=1):
        rec = records[evidence_id]
        role, voice = rec.get("speaker_role"), rec.get("voice") or "not recorded"
        account = str(rec.get("account") or "").strip()
        if role and account and account.casefold() in str(role).casefold():
            role = None  # The list promises no customer names, and this role holds one.
        who = f"{role} ({voice})" if role else voice
        rows.append(f'| {n} | {SOURCE_TYPES.get(rec.get("source"), "Other")} '
                    f'| {_cell(rec.get("date") or "undated")} | {_cell(who)} '
                    f'| {link(rec.get("url"))} |')
    return rows


def _for_readers(region: str) -> str:
    """A question-sheet region without its notes to the author and pointers into the run folder."""
    return "\n".join(
        line for line in region.split("\n")
        if not (line.startswith("_") and line.rstrip().endswith("_"))
        and not line.startswith("  - The tree records"))


def _part_1(document: str) -> str:
    text, found, _ = document.partition("\n" + PART_2 + "\n")
    if not found:
        raise ValueError(f"summary.md has no line {PART_2!r}, so the page cannot tell the argument "
                         f"from the method section, which is not published. Put the line back "
                         f"above section 8")
    text = text.rstrip()
    if text.endswith("\n---"):
        text = text[:-len("---")]
    text = re.sub(r"\A\s*# [^\n]*\n", "", text)
    text = text.replace("## Part 1 — For everyone\n", "", 1)
    return text.replace("_No knowledge of the discovery tool is needed to read this part._\n", "", 1)


def build(document: str, tree, ledger, title: str) -> str:
    """The whole page. Raises UnknownCitation, CitedRange, or ValueError when the document's
    own structure is broken."""
    text = _part_1(document)
    for name in ("alternatives", "risks", "tasks"):
        region = summary._extract(text, name)
        if region is not None:
            text = text.replace(region, _for_readers(region))
    region = summary._extract(text, "tree")
    if region is not None:
        listed = "\n".join(tree_list(tree))
        text = text.replace(region, _MERMAID.sub(lambda _: listed, region))
    text = _COMMENT.sub("", text)
    spans = ranges(text)
    if spans:
        raise CitedRange(spans)
    text, ids = number_citations(text)
    parts = [f"# {title}", text.strip(), "## Sources", "\n".join(source_rows(ids, ledger))]
    return re.sub(r"\n{3,}", "\n\n", "\n\n".join(parts)) + "\n"


def source_count(text: str) -> int:
    return len(re.findall(r"^\| \d+ \|", text.rsplit("\n## Sources\n", 1)[-1], re.M))
