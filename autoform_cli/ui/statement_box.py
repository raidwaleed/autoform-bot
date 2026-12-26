"""A statement's box on its chapter page: heading, status mark, statement and notes, metadata rows, and
the disclosure of what it uses and what uses it."""

from __future__ import annotations

import html
import re
from collections.abc import Mapping
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote

import html5lib

from .. import status
from .._fs import relative as _relative
from .._fs import resolve as _resolve
from ..graph import Graph, Node
from ..lean import SourceLinker, declaration_names
from ..markdown import HEADING as _HEADING
from ..markdown import NOTES_BOX, STATEMENT_BOX, boxed, converted_alone
from ..markdown import outside_fences as _outside_fences
from ..status import is_definition
from . import graph_pages, graph_views
from .lean_blocks import _lean_blocks, _lean_presentation, _search_names
from .markdown_html import _as_fenced, _convert_body, _protect_markdown_in_html
from .site_index import _declaration_label
from .titles import _display_title, _plain_title, _title_html


def _render_environment(
    node: Node,
    *,
    anchor: str,
    graph: Graph,
    statuses: dict[str, status.NodeStatus],
    used_by: dict[str, list[str]],
    informally_used_by: dict[str, list[str]],
    formalizing: Mapping[str, str],
    linker: SourceLinker,
    links: Mapping[str, str],
    repo_root: Path,
    statements: dict[str, tuple[str, str]],
    reviews: dict[str, str],
) -> tuple[str, int, list[str]]:
    node_status = statuses[node.id]
    caption = _declaration_label(node)
    # The statement as checked: the text the graph parsed, with its links
    # resolved from the chapter page it is published on.
    statement, remainder = statements[node.id]

    # References in either chunk may be used by the other. If one chunk is
    # preconverted, render both with the shared article context: otherwise its
    # consumed definitions would leave the remaining Markdown links unresolved.
    if converted_alone(_as_fenced(statement), _as_fenced(remainder)):
        _, references, _ = _convert_body("\n\n".join((statement, remainder)))
        statement, remainder = (
            _protect_markdown_in_html(part, references=references, force=True) for part in (statement, remainder)
        )
        statement, proof = _split_converted_proof_sketch(statement)
        if proof:
            remainder = f"{proof}\n\n{remainder}" if remainder else proof
        # Only once converted: inside a container, an author's "<" could close it.
        remainder = _isolate_converted_headings(remainder)
    else:
        statement, proof = _split_markdown_proof_sketch(statement)
        if proof:
            remainder = f"{proof}\n\n{remainder}" if remainder else proof
        remainder = _isolate_notes_headings(remainder)

    code_links, implementation_rows, linked, unresolved = _lean_presentation(node, linker)
    source_link = _vault_source_link(node, repo_root=repo_root, linker=linker)
    meta_rows = implementation_rows
    if mathlib_names := declaration_names(node.mathlib_declaration or ""):
        # As text; check warns about a name no pinned name list holds.
        meta_rows.append(("Mathlib", " · ".join(f"<code>{html.escape(name)}</code>" for name in mathlib_names)))
    if node_status.key == "conditional":
        # A conditional proof must never read as finished, so the open
        # statements it rests on are named on the statement itself.
        assumed = _node_references(node_status.assumes, graph=graph, statuses=statuses, links=links)
        meta_rows.append(("Assumes", f"{assumed} (open statements without a recorded Lean proof)"))
    if node.discussion:
        meta_rows.append(("Discussion", _discussion_link(node.discussion, linker)))
    meta = _render_rows(meta_rows, css_class="bp-meta")
    dependencies = _dependency_disclosure(
        node,
        graph=graph,
        statuses=statuses,
        used_by=used_by,
        informally_used_by=informally_used_by,
        links=links,
    )

    # amsthm distinguishes the two: a proposition is set in italics, a
    # definition upright. leanblueprint keeps that distinction on the web.
    display_key = graph_views.display_status_key(node, node_status)
    display_state = graph_views.display_state(node, node_status)
    display_label = display_state.label
    style = (
        "theorem-style-definition"
        if node.catalog == "module" or is_definition(node)
        else "theorem-style-plain"
    )
    # A checked inventory is fully proved, so it keeps the tick. A project that
    # tracks no Lean marks no status, and its box keeps the neutral rule. The
    # states with a white light fill (ready to prove, statement formalized,
    # ready to state, planned) take a ring, as the explorer's swatches leave
    # them unfilled, so an unproved statement's mark is not a proved one's dot
    # in a near-identical green.
    if node_status.key in {"fully_proved", "mathlib"}:
        mark = "✓"
    elif display_state.fill == "#FFFFFF":
        mark = "○"
    else:
        mark = "●"
    tracked = graph.tracks_lean
    status_class = f" bp-{display_key}" if tracked else ""
    status_mark = (
        f'<span class="bp-mark" role="img" aria-label="{html.escape(display_label, quote=True)}" '
        f'title="{html.escape(display_label, quote=True)}" data-search-exclude>{mark}</span>'
        if tracked
        else ""
    )

    # The statement is headed by its name, with its kind above it as on the map's
    # reader. A title that is only the kind word, or empty, leaves the kind as the name.
    shown = _display_title(node.title, caption)
    kind_line = f'<span class="bp-thmcaption" data-search-exclude>{html.escape(caption)}</span>' if shown else ""
    # The "#" link's only text is "#", so its name says which statement it links to: by its kind when the title reads
    # as nothing but spaces, as formulas such as `$\,$ $\,$` do.
    permalink_label = f"Link to {_plain_title(shown).strip() or caption}"

    # Marked as the search index marks it, so the book can tell a result's card from the page alone. A card is never a
    # container (_group_nodes).
    result = ' data-autoform-result=""' if graph_pages.is_result(node, container=False) else ""
    lines = [
        f'<div class="bp-thmwrapper {style}{status_class}" '
        f'data-autoform-node-id="{html.escape(node.id, quote=True)}"{result} markdown="1">',
        f'<h4 class="bp-thmheading" id="{html.escape(anchor, quote=True)}">',
        f"{kind_line}"
        f'<span class="bp-thmtitle">{_title_html(shown or caption)}</span>'
        f"{code_links}"
        f"{source_link}"
        f'<a class="bp-permalink" href="#{html.escape(anchor, quote=True)}" '
        f'aria-label="{html.escape(permalink_label, quote=True)}" data-search-exclude>#</a>'
        f"{status_mark}",
        "</h4>",
        *_search_names(node),
        *boxed(statement, STATEMENT_BOX),
        # A review shows a card's Lean in its packet, after the read-back, so the Lean does not frame the testimony.
        *(_lean_blocks(node, linker, links=links, formalizing=formalizing) if node.id not in reviews else []),
    ]
    if remainder:
        lines.extend(boxed(remainder, NOTES_BOX))
    if meta:
        lines.append(meta)
    if dependencies:
        lines.append(dependencies)
    if node.id in reviews:
        lines.extend(["", reviews[node.id], ""])
    lines.append("</div>")
    return "\n".join(lines), linked, unresolved


#: Opening label of a proof-sketch paragraph split out below the theorem box (#908).
_PROOF_LABEL = re.compile(r"Proof(?:\s+sketch)?", re.IGNORECASE)
_PROOF_CANDIDATE_LINE = re.compile(r"^ {0,3}(?:\*\*|__)(proof)", re.IGNORECASE)
_VOID_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
)
_CLOSES_P = frozenset(
    {
        "address", "article", "aside", "blockquote", "details", "div", "dl", "fieldset", "figcaption", "figure",
        "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hgroup", "hr", "main", "menu", "nav", "ol",
        "p", "pre", "section", "table", "ul",
    }
)
_NON_CLAIM_TAGS = frozenset({"script", "style", "template", "noscript"})


def _consume_parenthetical(text: str, start: int) -> int | None:
    """Advance past optional whitespace and one balanced ``(...)`` group starting at *start*."""
    index = start
    while index < len(text) and text[index].isspace():
        index += 1
    if index >= len(text) or text[index] != "(":
        return None
    depth = 0
    while index < len(text):
        char = text[index]
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return index + 1
        index += 1
    return None


def _is_proof_paragraph_html(paragraph_html: str, *, sentinel: re.Pattern[str] | None = None) -> bool:
    """Whether *paragraph_html* opens with ``**Proof.**`` or ``**Proof sketch.**`` (optional parenthetical)."""
    fragment = html5lib.parseFragment(paragraph_html, treebuilder="etree", namespaceHTMLElements=False)
    paragraph = next((child for child in fragment if child.tag == "p"), None)
    if paragraph is None or (paragraph.text or "").strip():
        return False
    if len(paragraph) == 0 or paragraph[0].tag != "strong":
        return False
    strong = paragraph[0]
    head = strong.text or ""
    if sentinel is not None:
        head = sentinel.sub("", head)
    if _PROOF_LABEL.match(head) is None:
        return False
    bold_text = "".join(strong.itertext())
    if sentinel is not None:
        bold_text = sentinel.sub("", bold_text)
    after_text = (strong.tail or "") + "".join("".join(sib.itertext()) + (sib.tail or "") for sib in list(paragraph)[1:])
    match = _PROOF_LABEL.match(bold_text)
    if match is None:
        return False
    pos = match.end()
    paren_in_bold = _consume_parenthetical(bold_text, pos)
    end_in_bold = paren_in_bold if paren_in_bold is not None else pos
    if bold_text[end_in_bold:] == "." and (not after_text or after_text[0].isspace()):
        return True
    if end_in_bold == len(bold_text) and after_text.startswith(".") and (
        len(after_text) == 1 or after_text[1].isspace()
    ):
        return True
    if pos == len(bold_text):
        paren_after = _consume_parenthetical(after_text, 0)
        if (
            paren_after is not None
            and after_text[paren_after : paren_after + 1] == "."
            and (len(after_text) == paren_after + 1 or after_text[paren_after + 1].isspace())
        ):
            return True
    return False


class _TopLevelProofFinder(HTMLParser):
    """Locate the first top-level proof-sketch paragraph after a claim in converted statement HTML."""

    def __init__(self, rendered: str, *, sentinel: re.Pattern[str] | None = None) -> None:
        super().__init__(convert_charrefs=False)
        self.rendered = rendered
        self.sentinel = sentinel
        self.line_starts = [0]
        at = -1
        while (at := rendered.find("\n", at + 1)) >= 0:
            self.line_starts.append(at + 1)
        self.stack: list[str] = []
        self.has_claim = False
        self.candidate_p_start: int | None = None
        self.first_p_has_content = False
        self.split_at: int | None = None

    def _offset(self) -> int:
        lineno, col = self.getpos()
        return self.line_starts[lineno - 1] + col

    def _finish_p(self, end_offset: int) -> None:
        if self.candidate_p_start is not None:
            if _is_proof_paragraph_html(self.rendered[self.candidate_p_start:end_offset], sentinel=self.sentinel):
                self.split_at = self.candidate_p_start
            else:
                self.has_claim = True
                self.candidate_p_start = None
        elif self.first_p_has_content:
            self.has_claim = True

    def _close_open_p_if_needed(self, tag: str, pos: int) -> None:
        if self.stack and self.stack[-1] == "p" and tag in _CLOSES_P:
            if len(self.stack) == 1:
                self._finish_p(pos)
            self.stack.pop()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.split_at is not None:
            return
        lower = tag.lower()
        pos = self._offset()
        self._close_open_p_if_needed(lower, pos)
        if self.split_at is not None:
            return
        if not self.stack:
            classes = (dict(attrs).get("class") or "").split()
            if lower == "div" and "bp-body-link-validation" in classes:
                self.stack.append(lower)
            elif lower == "p":
                if self.has_claim:
                    self.candidate_p_start = pos
                else:
                    self.first_p_has_content = False
                self.stack.append(lower)
            else:
                if lower not in _NON_CLAIM_TAGS:
                    self.has_claim = True
                if lower not in _VOID_TAGS:
                    self.stack.append(lower)
        else:
            if len(self.stack) == 1 and self.stack[0] == "p" and not self.has_claim:
                self.first_p_has_content = True
            if lower not in _VOID_TAGS:
                self.stack.append(lower)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.split_at is not None:
            return
        lower = tag.lower()
        pos = self._offset()
        self._close_open_p_if_needed(lower, pos)
        if self.split_at is not None:
            return
        if not self.stack:
            if lower not in _NON_CLAIM_TAGS:
                self.has_claim = True
        elif len(self.stack) == 1 and self.stack[0] == "p" and not self.has_claim:
            self.first_p_has_content = True

    def handle_endtag(self, tag: str) -> None:
        if self.split_at is not None:
            return
        lower = tag.lower()
        if lower not in self.stack:
            return
        while self.stack:
            popped = self.stack.pop()
            if popped == lower:
                break
        if not self.stack and lower == "p":
            pos = self._offset()
            gt = self.rendered.find(">", pos)
            end_offset = len(self.rendered) if gt < 0 else gt + 1
            self._finish_p(end_offset)

    def handle_data(self, data: str) -> None:
        if self.split_at is not None or not data.strip():
            return
        if not self.stack:
            self.has_claim = True
        elif len(self.stack) == 1 and self.stack[0] == "p" and not self.has_claim:
            self.first_p_has_content = True

    def handle_entityref(self, name: str) -> None:
        if self.split_at is not None:
            return
        if not self.stack:
            self.has_claim = True
        elif len(self.stack) == 1 and self.stack[0] == "p" and not self.has_claim:
            self.first_p_has_content = True

    def handle_charref(self, name: str) -> None:
        self.handle_entityref(name)


def _split_converted_proof_sketch(
    rendered: str, *, sentinel: re.Pattern[str] | None = None
) -> tuple[str, str]:
    """Split converted statement HTML before its first top-level proof-sketch paragraph after a claim."""
    lowered = rendered.lower()
    if "<p" not in lowered or "strong>" not in lowered or "proof" not in lowered:
        return rendered, ""
    finder = _TopLevelProofFinder(rendered, sentinel=sentinel)
    finder.feed(rendered)
    finder.close()
    if finder.split_at is None and finder.candidate_p_start is not None:
        finder._finish_p(len(rendered))
    if finder.split_at is None:
        return rendered, ""
    return rendered[: finder.split_at].rstrip(), rendered[finder.split_at :].lstrip("\n")


def _split_markdown_proof_sketch(statement: str) -> tuple[str, str]:
    """Split plain Markdown before its first top-level proof-sketch paragraph after a claim."""
    lines = statement.split("\n")
    candidate_lines: list[int] = []
    marked_lines: list[str] = []
    used = set(statement)
    free = (chr(point) for point in range(0xE000, 0xF900) if chr(point) not in used)
    open_mark: str | None = None
    close_mark: str | None = None
    for line_no, line in enumerate(lines):
        match = _PROOF_CANDIDATE_LINE.match(line)
        if match is None:
            marked_lines.append(line)
            continue
        if open_mark is None or close_mark is None:
            open_mark, close_mark = next(free), next(free)
        candidate_index = len(candidate_lines)
        candidate_lines.append(line_no)
        end = match.end(1)
        marked_lines.append(f"{line[:end]}{open_mark}{candidate_index}{close_mark}{line[end:]}")
    if not candidate_lines or open_mark is None or close_mark is None:
        return statement, ""
    try:
        rendered, _, _ = _convert_body("\n".join(marked_lines))
    except RecursionError:
        return statement, ""
    sentinel = re.compile(f"{re.escape(open_mark)}(\\d+){re.escape(close_mark)}")
    _, proof_html = _split_converted_proof_sketch(rendered, sentinel=sentinel)
    if not proof_html:
        return statement, ""
    fragment = html5lib.parseFragment(proof_html, treebuilder="etree", namespaceHTMLElements=False)
    paragraph = next((child for child in fragment if child.tag == "p"), None)
    if paragraph is None or len(paragraph) == 0 or paragraph[0].tag != "strong":
        return statement, ""
    found = sentinel.search(paragraph[0].text or "")
    if found is None:
        return statement, ""
    split_line = candidate_lines[int(found.group(1))]
    claim = "\n".join(lines[:split_line]).rstrip()
    if not claim:
        return statement, ""
    return claim, "\n".join(lines[split_line:])


#: A heading of a card's notes as the body converter writes it, on a line of its own.
_CONVERTED_HEADING = re.compile(r"<h([1-6])>(.*)</h\1>")


def _isolated_heading(level: int, markdown: str, title: str, words: str) -> str:
    """A notes heading that starts no search record but keeps its words in its card's.

    MkDocs Material's search starts a record at every heading with an id and
    ends it with the heading's parent. So the heading gets a parent of its own
    and is kept out of search, and a hidden copy of its words follows that
    parent, in the card's record. Material removes the attribute's value from
    the page; without one, a link check would read it as a data: URL.
    """
    return (
        f'\n\n<div class="bp-notes-heading"{markdown}>\n'
        f'<h{level} data-search-exclude="1"{markdown}>{title}</h{level}>\n</div>\n\n'
        f'<div class="bp-search-text" hidden>{words}</div>\n\n'
    )


def _isolate_notes_headings(text: str) -> str:
    """Isolate each heading of notes the site converts itself, which hold no "<".

    The heading stays Markdown that md_in_html reads in its own element, so it
    looks, links and takes its id as before. Without a "<", none of the
    author's text can close a container.
    """

    def isolate(line: str) -> str:
        match = _HEADING.match(line)
        if match is None:
            return line
        hashes, title = match.groups()
        return _isolated_heading(len(hashes), ' markdown="1"', title, html.escape(title, quote=False))

    return _outside_fences(text, isolate) if text else text


def _isolate_converted_headings(rendered: str) -> str:
    """Isolate each heading of notes render converted first, as their HTML."""

    def isolate(line: str) -> str:
        match = _CONVERTED_HEADING.fullmatch(line)
        if match is None:
            return line
        level, title = match.groups()
        words = html.escape(html.unescape(re.sub(r"<[^>]*>", "", title)), quote=False)
        return _isolated_heading(int(level), "", title, words).strip("\n")

    return "\n".join(isolate(line) for line in rendered.split("\n"))


def _vault_source_link(node: Node, *, repo_root: Path, linker) -> str:
    """Link a statement to the Markdown article it was authored in.

    The graph view and the published statement are both derived. This is the
    file a reader edits, so it is worth one click from the statement itself.
    """
    if not linker.repository_url or not linker.ref or not linker.links_blueprint:
        return ""
    try:
        relative = _relative(_resolve(node.path), repo_root).as_posix()
    except ValueError:
        return ""
    relative = linker.spellings.get(relative, relative)
    href = (
        f"{linker.repository_url}/blob/{quote(linker.ref, safe='')}/"
        f"{quote(relative, safe='/')}"
    )
    label = html.escape(f"Edit the Markdown source for {node.title}", quote=True)
    icon = (
        '<svg class="bp-source-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
        '<path d="M4 4h9l7 7v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z"/>'
        '<path d="M13 4v7h7"/></svg>'
    )
    return (
        f'<a class="bp-source-link" href="{html.escape(href, quote=True)}" '
        f'aria-label="{label}" title="{label}">{icon}</a>'
    )


def _dependency_disclosure(
    node: Node,
    *,
    graph: Graph,
    statuses: dict[str, status.NodeStatus],
    used_by: dict[str, list[str]],
    informally_used_by: dict[str, list[str]],
    links: Mapping[str, str],
) -> str:
    """Hide DAG relations behind a native, keyboard-accessible disclosure.

    Informal links get rows of their own after the counted ones, so a reader
    never takes one for a prerequisite that status waits on.
    """
    rows: list[tuple[str, str]] = []

    def references(
        node_ids: list[str] | tuple[str, ...], *, used_by_row: bool = False, informal: bool = False
    ) -> str:
        return _node_references(
            node_ids,
            graph=graph,
            statuses=statuses,
            links=links,
            relation_node=node,
            used_by_row=used_by_row,
            informal=informal,
        )

    if node.statement_dependencies:
        rows.append(("Statement uses", references(node.statement_dependencies)))
    proof_only = [other for other in node.proof_dependencies if other not in node.statement_dependencies]
    if proof_only:
        rows.append(("Proof uses", references(proof_only)))
    if node.informal_dependencies:
        rows.append(("Informally uses", references(node.informal_dependencies, informal=True)))
    if used_by[node.id]:
        rows.append(("Used by", references(used_by[node.id], used_by_row=True)))
    if informally_used_by[node.id]:
        rows.append(("Informally used by", references(informally_used_by[node.id], informal=True)))
    if not rows:
        return ""

    # The summary counts each direction that has any, so a reader can tell
    # from the closed line whether opening it is worth it. Informal links are
    # counted apart, in both directions together.
    uses = len(dict.fromkeys((*node.statement_dependencies, *node.proof_dependencies)))
    informal = len(node.informal_dependencies) + len(informally_used_by[node.id])
    sides = (
        f"Uses {uses:,}" if uses else "",
        f"Used by {len(used_by[node.id]):,}" if used_by[node.id] else "",
        f"Informal links {informal:,}" if informal else "",
    )
    label = " · ".join(side for side in sides if side)
    body = _render_rows(rows, css_class="bp-dependency-body")
    return f'<details class="bp-dependencies"><summary>{label}</summary>{body}</details>'


def _node_references(
    node_ids: list[str] | tuple[str, ...],
    *,
    graph: Graph,
    statuses: dict[str, status.NodeStatus],
    links: Mapping[str, str],
    relation_node: Node | None = None,
    used_by_row: bool = False,
    informal: bool = False,
) -> str:
    """Link each node by the name its statement shows, coloured by its derived state when the project tracks Lean.

    A catalog is coloured as neutrally as its own environment, checked or not.
    Dependency rows additionally describe the original pair's typed counts, and
    informal rows say that status does not count the link; other callers,
    including assumed statements, retain their original labels.
    """
    rendered = []
    for other_id in node_ids:
        other = graph.nodes[other_id]
        caption = _declaration_label(other)
        label = _title_html(_display_title(other.title, caption) or caption)
        # The dot before a reference shows its status, which a project that tracks no Lean has none of.
        key = graph_views.display_status_key(other, statuses[other_id])
        status_class = f" bp-ref-{key}" if graph.tracks_lean else ""
        relation_attributes = ""
        if informal:
            relation_attributes = 'title="informal use, which derived status does not count" '
        elif relation_node is not None:
            owner, endpoint = (other, relation_node.id) if used_by_row else (relation_node, other_id)
            counts = (
                (owner.statement_dependencies.count(endpoint), "statement"),
                (owner.proof_dependencies.count(endpoint), "proof"),
            )
            weights = ", ".join(
                f"{count} {kind} {'dependency' if count == 1 else 'dependencies'}"
                for count, kind in counts if count
            )
            if weights:
                relation_attributes = f'title="{html.escape(weights, quote=True)}" '
        rendered.append(
            f'<a class="bp-ref{status_class}" '
            f'{relation_attributes}href="{html.escape(links[other_id], quote=True)}">{label}</a>'
        )
    return ' <span class="bp-ref-sep">·</span> '.join(rendered)


def _render_rows(rows: list[tuple[str, str]], *, css_class: str) -> str:
    if not rows:
        return ""
    body = "".join(
        f'<div class="bp-row"><span class="bp-key">{key}</span><span class="bp-value">{value}</span></div>'
        for key, value in rows
    )
    return f'<div class="{css_class}">{body}</div>'


def _discussion_link(discussion: str, linker: SourceLinker) -> str:
    if discussion.startswith(("http://", "https://")):
        url = discussion
        label = discussion
    elif linker.repository_url and discussion.lstrip("#").isdigit():
        number = discussion.lstrip("#")
        url = f"{linker.repository_url}/issues/{number}"
        label = f"#{number}"
    else:
        return html.escape(discussion)
    return f'<a href="{html.escape(url, quote=True)}">{html.escape(label)}</a>'
