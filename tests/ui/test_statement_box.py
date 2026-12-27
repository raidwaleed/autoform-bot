"""The relations a statement's box lists (:mod:`autoform_cli.ui.statement_box`), for graphs the loader builds."""

from __future__ import annotations

import copy
from pathlib import Path

import html5lib
import pytest

from autoform_cli import status
from autoform_cli.graph import Graph, load_graph
from autoform_cli.lean import SourceLinker
from autoform_cli.markdown import site_converter
from autoform_cli.ui import statement_box


def _graph(tmp_path: Path, title: str = "A") -> Graph:
    """F uses A in its statement and its proof, each listed twice, which the loader reads as one use of each kind."""
    roadmap = tmp_path / "roadmap"
    roadmap.mkdir()
    (roadmap / "README.md").write_text("# Chapter\n\n- [A](A.md)\n- [F](F.md)\n", encoding="utf-8")
    (roadmap / "A.md").write_text(f"# {title}\n\nAn authored base.\n", encoding="utf-8")
    (roadmap / "F.md").write_text(
        "# F\n\nAn authored result.\n\n## Depends on\n\n- [A](A.md)\n- [A again](A.md)\n\n"
        "## Proof depends on\n\n- [A](A.md)\n- [A again](A.md)\n", encoding="utf-8",
    )
    graph = load_graph(tmp_path)
    assert graph.nodes["F"].statement_dependencies == ("A",) and graph.nodes["F"].proof_dependencies == ("A",)
    return graph


@pytest.mark.parametrize(("box", "other"), [("F", "A"), ("A", "F")], ids=["uses", "used-by"])
def test_a_reference_shared_by_statement_and_proof_names_both_kinds_in_one_row(tmp_path: Path, box: str, other: str) -> None:
    """F's box lists A among what it uses, and A's box lists F among what uses it: both rows describe F's use of A."""
    graph = _graph(tmp_path)
    before = copy.deepcopy(graph)
    markup = statement_box._dependency_disclosure(
        graph.nodes[box], graph=graph, statuses=status.derive(graph),
        used_by={"A": ["F"], "F": []}, informally_used_by={"A": [], "F": []}, links={"A": "A.html", "F": "F.html"},
    )
    tree = html5lib.parseFragment(markup, namespaceHTMLElements=False)
    link = next(link for link in tree.iter("a") if link.get("href") == f"{other}.html")
    assert "".join(link.itertext()) == other
    # The counts describe the link; they do not rename it.
    assert link.get("aria-label") is None
    assert link.get("title") == "1 statement dependency, 1 proof dependency"
    assert "Proof uses" not in "".join(tree.itertext())
    assert graph == before


def test_an_annotated_reference_keeps_its_titles_math_and_code_and_escapes_its_text(tmp_path: Path) -> None:
    graph = _graph(tmp_path, r'Groups $x$ and `$literal$` "quoted" & rings')
    before = copy.deepcopy(graph)
    options = {"graph": graph, "statuses": status.derive(graph), "links": {"A": "A.html", "F": "F.html"}}
    plain_markup = statement_box._node_references(["A"], **options)
    annotated_markup = statement_box._node_references(["A"], **options, relation_node=graph.nodes["F"])
    plain = next(html5lib.parseFragment(plain_markup, namespaceHTMLElements=False).iter("a"))
    annotated = next(html5lib.parseFragment(annotated_markup, namespaceHTMLElements=False).iter("a"))
    assert plain.get("title") is None and plain.get("href") == annotated.get("href") == "A.html"
    assert set(annotated.attrib) == {"class", "href", "title"} and annotated.get("aria-label") is None
    assert annotated.get("title") == "1 statement dependency, 1 proof dependency"
    # The annotation leaves the label as the plain reference draws it: the formula marked for MathJax, the code literal.
    for link in (plain, annotated):
        assert [node.text for node in link.iter("code")] == ["$literal$"]
        assert [node.text for node in link.iter("span")] == [r"\(x\)"]
        assert all(node.tag not in {"script", "img", "iframe"} for node in link.iter())
    assert "".join(plain.itertext()) == "".join(annotated.itertext())
    assert '&quot;quoted&quot; &amp; rings' in annotated_markup and plain_markup.split(">", 1)[1] in annotated_markup
    assert graph == before


def test_the_statement_box_ends_before_a_proof_sketch_and_renders_it_upright(tmp_path: Path) -> None:
    graph = _graph(tmp_path)
    linker = SourceLinker(None)
    statuses = status.derive(graph)
    node = graph.nodes["F"]
    statements = {
        "F": (
            "If $n$ is even, then $4$ divides $n^2$.\n\n**Proof sketch.** Write $n = 2k$; then $n^2 = 4k^2$.",
            "",
        )
    }
    rendered, _, _ = statement_box._render_environment(
        node,
        anchor="F",
        graph=graph,
        statuses=statuses,
        used_by={"A": ["F"], "F": []},
        informally_used_by={"A": [], "F": []},
        formalizing={},
        linker=linker,
        links={"A": "A.html", "F": "F.html"},
        repo_root=tmp_path,
        statements=statements,
        reviews={},
    )
    conv = site_converter()
    html = conv.convert(rendered)
    tree = html5lib.parseFragment(html, namespaceHTMLElements=False)
    thmcontent = next(el for el in tree.iter() if "bp-thmcontent" in el.get("class", "").split())
    thmcontent_text = "".join(thmcontent.itertext())
    assert "divides" in thmcontent_text
    assert "Proof sketch" not in thmcontent_text
    assert "Write" not in thmcontent_text

    wrapper = next(el for el in tree.iter() if "bp-thmwrapper" in el.get("class", "").split())
    wrapper_text = "".join(wrapper.itertext())
    assert "Proof sketch." in wrapper_text
    assert "Write" in wrapper_text


def test_the_statement_box_converted_path_cuts_proof_sketch(tmp_path: Path) -> None:
    graph = _graph(tmp_path)
    linker = SourceLinker(None)
    statuses = status.derive(graph)
    node = graph.nodes["F"]
    statements = {
        "F": (
            "If $a < b$, then $4$ divides $n^2$.\n\n**Proof sketch.** Write $n = 2k$; then $n^2 = 4k^2$.",
            "",
        )
    }
    rendered, _, _ = statement_box._render_environment(
        node,
        anchor="F",
        graph=graph,
        statuses=statuses,
        used_by={"A": ["F"], "F": []},
        informally_used_by={"A": [], "F": []},
        formalizing={},
        linker=linker,
        links={"A": "A.html", "F": "F.html"},
        repo_root=tmp_path,
        statements=statements,
        reviews={},
    )
    conv = site_converter()
    html = conv.convert(rendered)
    tree = html5lib.parseFragment(html, namespaceHTMLElements=False)
    thmcontent = next(el for el in tree.iter() if "bp-thmcontent" in el.get("class", "").split())
    thmcontent_text = "".join(thmcontent.itertext())
    assert "divides" in thmcontent_text
    assert "Proof sketch" not in thmcontent_text
    assert "Write" not in thmcontent_text

    wrapper = next(el for el in tree.iter() if "bp-thmwrapper" in el.get("class", "").split())
    wrapper_text = "".join(wrapper.itertext())
    assert "Proof sketch." in wrapper_text
    assert "Write" in wrapper_text


@pytest.mark.parametrize(
    "lead",
    [
        "**Proof.**",
        "**Proof**.",
        "**Proof sketch.**",
        "**Proof sketch**.",
        "**Proof (sketch).**",
        "**Proof (sketch)**.",
        "**Proof** (sketch).",
        "**Proof.** (sketch)",
        "**Proof (by induction).**",
        "**Proof** (by induction).",
        "**Proof (by induction)**.",
        "**Proof sketch (informal).**",
        "**Proof sketch** (informal).",
        "**Proof sketch (informal)**.",
    ],
)
def test_proof_lead_variations_split_correctly(lead: str) -> None:
    text = f"If $n$ is even, then $4$ divides $n^2$.\n\n{lead} Write $n = 2k$."
    claim, sketch = statement_box._split_markdown_statement(text)
    assert claim == "If $n$ is even, then $4$ divides $n^2$."
    assert sketch == f"{lead} Write $n = 2k$."


def test_proof_lead_without_claim_or_non_top_level_does_not_split() -> None:
    # No claim above it: does not split
    no_claim = "**Proof sketch.** Write $n = 2k$."
    assert statement_box._split_markdown_statement(no_claim) == (no_claim, "")

    # Inside blockquote: does not split
    in_quote = "Claim.\n\n> **Proof sketch.** Inside quote."
    assert statement_box._split_markdown_statement(in_quote) == (in_quote, "")

    # Inside list: does not split
    in_list = "Claim.\n\n- **Proof sketch.** Inside list."
    assert statement_box._split_markdown_statement(in_list) == (in_list, "")

    # Inside code fence: does not split
    in_fence = "Claim.\n\n```text\n**Proof.** not real proof\n```"
    assert statement_box._split_markdown_statement(in_fence) == (in_fence, "")

    # Remark stays in the box: does not split
    remark = "Claim.\n\n**Remark.** This remark can carry a hypothesis."
    assert statement_box._split_markdown_statement(remark) == (remark, "")

