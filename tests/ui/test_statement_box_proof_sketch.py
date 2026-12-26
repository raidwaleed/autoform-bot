"""Display-only splitting of top-level Proof / Proof sketch paragraphs out of the statement box (#908 point 2)."""

from __future__ import annotations

from pathlib import Path

import html5lib
import pytest

from autoform_cli.audit import audit_blueprint
from autoform_cli.graph import load_graph
from autoform_cli.markdown import (
    article_parts,
    published_markdown,
    published_page,
    site_converter,
    statement_and_notes,
)
from autoform_cli.review import canonical_statement
from autoform_cli.search import search_blueprint
from autoform_cli.ui.render import render_site
from tests.facts_fixture import write_annotated


def _build_project(
    tmp_path: Path,
    body: str,
    *,
    declaration: str = "theorem",
    notes: str = "",
    sources: str = "- [Paper](../sources.md)",
    extra_base_body: str = "The base object.",
    extra_chapter_body: str = "",
    lean_names: str = "Project.top",
) -> Path:
    project = tmp_path / "project"
    roadmap = project / "blueprint" / "roadmap"
    roadmap.mkdir(parents=True)
    (project / "Project").mkdir()
    (project / "Project" / "Basic.lean").write_text(
        "namespace Project\n\ndef Base : Nat := 0\n\ntheorem top : True := trivial\n\nend Project\n",
        encoding="utf-8",
    )
    (project / "blueprint" / "sources.md").write_text("# Sources\n\nPaper.\n", encoding="utf-8")
    (project / "blueprint" / "README.md").write_text(
        "---\nkind: blueprint\n---\n\n# Overview\n\nOne sentence.\n\n- [Roadmap](roadmap/README.md)\n",
        encoding="utf-8",
    )
    (roadmap / "README.md").write_text(
        "---\n---\n\n# Roadmap\n\n"
        f"{extra_chapter_body}"
        "## Definitions\n\n- [Base](base.md)\n\n"
        "## Results\n\n- [Top](top.md)\n",
        encoding="utf-8",
    )
    write_annotated(
        roadmap / "base.md",
        f"---\ndeclaration: def\nstatement: formalized\nlean: Project.Base\n---\n\n# Base\n\n{extra_base_body}\n",
    )
    sections = []
    if notes:
        sections.append(notes)
    if sources:
        sections.append(f"## Sources\n\n{sources}")
    sections.append("## Depends on\n\n- [Base](base.md)")
    proof_fact = "\nproof: formalized" if declaration == "theorem" else ""
    write_annotated(
        roadmap / "top.md",
        f"---\ndeclaration: {declaration}\nstatement: formalized{proof_fact}\n"
        f"lean: {lean_names}\n---\n\n# Top\n\n{body}\n\n" + "\n\n".join(sections) + "\n",
    )
    coverage = project / "blueprint" / "coverage" / "README.md"
    coverage.parent.mkdir(exist_ok=True)
    coverage.write_text(
        "# Coverage\n\n"
        "| Area | Coverage | Evidence |\n"
        "| --- | --- | --- |\n"
        "| Project scope | MAPPED | Source audit pending |\n",
        encoding="utf-8",
    )
    return project


def _render_card(project: Path, out: Path, node_id: str = "top"):
    render_site(project / "blueprint", out, lean_root=project)
    chapter = (out / "roadmap/README.md").read_text(encoding="utf-8")
    tree = html5lib.parse(site_converter().convert(chapter), treebuilder="etree", namespaceHTMLElements=False)
    card = next(el for el in tree.iter() if el.get("data-autoform-node-id") == node_id)
    content = next(el for el in card.iter() if "bp-thmcontent" in el.get("class", "").split())
    notes = next((el for el in card.iter() if "bp-thmnotes" in el.get("class", "").split()), None)
    return chapter, card, content, notes


def _text(element) -> str:
    return " ".join("".join(element.itertext()).split())


@pytest.mark.parametrize("converted", [False, True], ids=["markdown", "converted"])
@pytest.mark.parametrize(
    "opener",
    [
        "**Proof.** Write $n = 2k$.",
        "**Proof**. Write $n = 2k$.",
        "**Proof sketch.** Write $n = 2k$.",
        "**Proof sketch**. Write $n = 2k$.",
        "__Proof.__ Write $n = 2k$.",
        "__Proof sketch__. Write $n = 2k$.",
        "**Proof (by induction).** Write $n = 2k$.",
        "**Proof (for $f(x) > 0$).** Write $n = 2k$.",
        "**Proof (by induction)**. Write $n = 2k$.",
        "**Proof** (by induction). Write $n = 2k$.",
        "**Proof sketch** (case $n \\ge 2$). Write $n = 2k$.",
        "**Proof** *(by induction)*. Write $n = 2k$.",
    ],
)
def test_proof_opener_variants_split_out_of_statement_box(tmp_path: Path, converted: bool, opener: str) -> None:
    claim = "If $n$ is even and $n<10$, then $4$ divides $n^2$." if converted else "If $n$ is even, then $4$ divides $n^2$."
    project = _build_project(tmp_path, f"{claim}\n\n{opener}")

    _, card, content, notes = _render_card(project, tmp_path / "out")

    assert "theorem-style-plain" in card.get("class", "").split()
    assert "4" in _text(content) and "Write" not in _text(content) and "Proof" not in _text(content)
    assert notes is not None
    assert "Proof" in _text(notes) and "Write" in _text(notes)
    # Order inside the card: claim box -> Lean block -> upright notes box.
    children = list(card)
    content_idx = children.index(content)
    notes_idx = children.index(notes)
    lean_indices = [
        idx
        for idx, el in enumerate(children)
        if "bp-lean-source" in el.get("class", "").split()
    ]
    assert lean_indices and content_idx < lean_indices[0] < notes_idx


@pytest.mark.parametrize("converted", [False, True], ids=["markdown", "converted"])
def test_standalone_proof_heading_with_subheading_and_existing_notes(tmp_path: Path, converted: bool) -> None:
    claim = "Claim with r<n." if converted else "Claim holds."
    body = f"{claim}\n\n**Proof.**\n\n$$a^2 + b^2 = c^2$$\n\n### Step one\n\nFollow the bound."
    project = _build_project(tmp_path, body, notes="## Notes\n\nLater note text.")

    _, _, content, notes = _render_card(project, tmp_path / "out")

    assert "Claim" in _text(content)
    assert "Step one" not in _text(content)
    assert notes is not None
    notes_text = _text(notes)
    assert "Proof." in notes_text
    assert "Step one" in notes_text
    assert "Later note text." in notes_text
    assert notes_text.index("Proof.") < notes_text.index("Step one") < notes_text.index("Later note text.")
    # Subheadings moved into .bp-thmnotes must be isolated from chapter search headings.
    assert any(
        "bp-notes-heading" in el.get("class", "").split()
        for el in notes.iter()
    )


@pytest.mark.parametrize("converted", [False, True], ids=["markdown", "converted"])
def test_definition_card_also_splits_proof_sketch(tmp_path: Path, converted: bool) -> None:
    claim = "Let $S$ satisfy $0<x$." if converted else "Let $S$ be a set."
    project = _build_project(
        tmp_path,
        f"{claim}\n\n**Proof sketch.** Check well-definedness.",
        declaration="def",
        lean_names="Project.Base",
    )

    _, card, content, notes = _render_card(project, tmp_path / "out")

    assert "theorem-style-definition" in card.get("class", "").split()
    assert "well-definedness" not in _text(content)
    assert notes is not None and "well-definedness" in _text(notes)


@pytest.mark.parametrize("converted", [False, True], ids=["markdown", "converted"])
def test_remark_stays_in_box_while_following_proof_splits(tmp_path: Path, converted: bool) -> None:
    claim = "Claim with r<n." if converted else "Claim holds."
    body = f"{claim}\n\n**Remark.** Hypothesis $n > 0$ matters.\n\n**Proof sketch.** Expand directly."
    project = _build_project(tmp_path, body)

    _, _, content, notes = _render_card(project, tmp_path / "out")

    content_text = _text(content)
    assert "Claim" in content_text
    assert "Remark." in content_text and "Hypothesis" in content_text
    assert "Expand directly." not in content_text
    assert notes is not None and "Expand directly." in _text(notes)


@pytest.mark.parametrize("converted", [False, True], ids=["markdown", "converted"])
@pytest.mark.parametrize(
    ("body", "must_contain"),
    [
        ("**Proof.** No claim above.", "No claim above."),
        ("[ref]: https://example.invalid/paper\n\n**Proof.** Only ref def above.", "Only ref def above."),
        ("Claim.\n\n**Remark.** Keep remark.", "Keep remark."),
        ("Claim.\n\n**Proof** is immediate.", "is immediate."),
        ("Claim.\n\n**Proof sketch** omitted.", "omitted."),
        ("Claim.\n\n**Proof of Theorem 1.** Named proof.", "Named proof."),
        ("Claim.\n\n***Proof.*** Bold italic.", "Bold italic."),
        ("Claim.\n\n**[Proof.](base.md)** Linked label.", "Linked label."),
        ("Claim.\n\n> **Proof.** Inside quote.", "Inside quote."),
        ("Claim.\n\n> Quote\n**Proof.** Lazy quote.", "Lazy quote."),
        ("Claim.\n\n- **Proof.** Inside list.", "Inside list."),
        ("Claim.\n\n- Item\n**Proof.** Lazy list.", "Lazy list."),
        ("Claim.\n**Proof.** Same paragraph.", "Same paragraph."),
        ("Claim.\n\n```text\n**Proof.** In fence.\n```", "In fence."),
        ("Claim.\n\n    **Proof.** In indented code.", "In indented code."),
        ("Claim.\n\n| A | B |\n| - | - |\n| **Proof.** Cell | ok |", "Cell"),
    ],
)
def test_non_matching_or_nested_proof_markers_stay_in_statement_box(
    tmp_path: Path, converted: bool, body: str, must_contain: str
) -> None:
    if converted:
        body = "For r<n.\n\n" + body if not body.startswith(("**Proof.**", "[ref]:")) else body + " Note r<n."
    project = _build_project(tmp_path, body)

    _, _, content, notes = _render_card(project, tmp_path / "out")

    assert must_contain in _text(content)
    if notes is not None:
        assert must_contain not in _text(notes)


def test_raw_div_proof_marker_on_converted_path_stays_in_statement_box(tmp_path: Path) -> None:
    body = 'Claim.\n\n<div markdown="1">\n\n**Proof.** Inside div.\n\n</div>'
    project = _build_project(tmp_path, body)

    _, _, content, notes = _render_card(project, tmp_path / "out")

    assert "Inside div." in _text(content)
    if notes is not None:
        assert "Inside div." not in _text(notes)


@pytest.mark.parametrize("converted", [False, True], ids=["markdown", "converted"])
def test_shared_reference_links_resolve_across_split_proof_and_notes(tmp_path: Path, converted: bool) -> None:
    claim = "See [Base][b] for r<n." if converted else "See [Base][b]."
    body = (
        f"{claim}\n\n"
        "**Proof sketch.** Apply [Paper][p] and [Base][b].\n\n"
        '[b]: base.md "Base title"'
    )
    notes = '## Notes\n\nFurther note with [Paper][p].\n\n[p]: https://example.invalid/paper "Paper title"'
    project = _build_project(tmp_path, body, notes=notes)

    chapter, _, content, notes_el = _render_card(project, tmp_path / "out")

    assert [(el.text, el.get("href")) for el in content.iter("a")] == [("Base", "#base")]
    assert notes_el is not None
    note_links = [(el.text, el.get("href")) for el in notes_el.iter("a")]
    assert ("Paper", "https://example.invalid/paper") in note_links
    assert ("Base", "#base") in note_links
    if converted:
        assert 'class="bp-body-link-validation" hidden markdown="1"' in chapter


def test_flagged_leaf_shown_as_typed_is_not_split(tmp_path: Path) -> None:
    body = "Claim <script>alert(1)</script>.\n\n**Proof.** Should stay as typed."
    project = _build_project(tmp_path, body)

    _, _, content, notes = _render_card(project, tmp_path / "out")

    assert "bp-as-typed" in {cls for el in content.iter() for cls in (el.get("class") or "").split()}
    assert "Should stay as typed." in _text(content)
    if notes is not None:
        assert "Should stay as typed." not in _text(notes)


def test_display_split_leaves_parsers_audit_review_and_search_unchanged(tmp_path: Path) -> None:
    body = "If $n$ is even, then $4$ divides $n^2$.\n\n**Proof sketch.** Write $n = 2k$; uniqueproofword."
    project = _build_project(tmp_path, body)
    blueprint = project / "blueprint"
    article_path = blueprint / "roadmap" / "top.md"
    raw = article_path.read_text(encoding="utf-8")
    visible = published_page(raw)

    assert "uniqueproofword" in article_parts(visible).statement
    assert "uniqueproofword" in statement_and_notes(visible)[0]
    assert any("uniqueproofword" in source for source, _ in published_markdown(visible))

    graph = load_graph(blueprint)
    assert "uniqueproofword" in canonical_statement(graph.nodes["top"])
    audit = audit_blueprint(blueprint)
    assert not any(f.code in {"missing-statement-text", "empty-statement-text"} for f in audit.findings)
    result = search_blueprint(blueprint, "uniqueproofword")
    assert any(hit.node_id == "top" for hit in result.hits)
