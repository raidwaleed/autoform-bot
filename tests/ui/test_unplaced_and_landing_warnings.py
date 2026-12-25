"""Warnings for unplaced statement cards linked in list items and dropped README lead text (#908 points 4 and 5)."""

from __future__ import annotations

from pathlib import Path

import pytest

from autoform_cli.__main__ import main
from autoform_cli.graph import load_graph
from autoform_cli.ui.render import publication_issues, render_site
from tests.facts_fixture import write_annotated

_UNPLACED_PREFIX = "a list item links an unplaced statement, so its card lands under "
_PLACEMENT_RULE = (
    "; only a standalone bullet item (-, * or +) on one line holding just the link places a card"
)
_DROPPED_LEAD = (
    "README.md: the landing page shows only the first sentence of the lead and leaves out the rest; "
    "keep the opening lead to one sentence"
)


def _vault(
    tmp_path: Path,
    *,
    readme: str = "# Overview\n\nOne sentence summarizing the project.\n\n- [Roadmap](roadmap/README.md)\n",
    chapter: str = "# Roadmap\n\n- [Base](base.md)\n- [Top](top.md)\n",
    extra_nodes: dict[str, str] | None = None,
) -> Path:
    project = tmp_path / "project"
    roadmap = project / "blueprint" / "roadmap"
    roadmap.mkdir(parents=True)
    (project / "Project").mkdir()
    (project / "Project" / "Basic.lean").write_text(
        "namespace Project\n\ndef Base : Nat := 0\n\ntheorem top : True := trivial\n\nend Project\n",
        encoding="utf-8",
    )
    (project / "blueprint" / "README.md").write_text(readme, encoding="utf-8")
    (roadmap / "README.md").write_text(chapter, encoding="utf-8")
    write_annotated(
        roadmap / "base.md",
        "---\ndeclaration: def\nstatement: formalized\nlean: Project.Base\n---\n\n"
        "# Base\n\nThe base object.\n\n## Depends on\n\nThis node has no prerequisites.\n",
    )
    write_annotated(
        roadmap / "top.md",
        "---\ndeclaration: theorem\nstatement: formalized\nproof: formalized\nlean: Project.top\n---\n\n"
        "# Top\n\nThe main result.\n\n## Depends on\n\n- [Base](base.md)\n",
    )
    for rel, content in (extra_nodes or {}).items():
        target = roadmap / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        write_annotated(target, content)
    coverage = project / "blueprint" / "coverage" / "README.md"
    coverage.parent.mkdir(exist_ok=True)
    coverage.write_text(
        "# Coverage\n\n| Area | Coverage | Evidence |\n| --- | --- | --- |\n"
        "| Scope | MAPPED | Source audit pending |\n",
        encoding="utf-8",
    )
    return project


def _unplaced_warnings(warnings: list[str] | tuple[str, ...]) -> list[str]:
    return [w for w in warnings if _UNPLACED_PREFIX in w]


def _lead_warnings(warnings: list[str] | tuple[str, ...]) -> list[str]:
    return [w for w in warnings if w.startswith("README.md: the landing page shows only the first sentence")]


@pytest.mark.parametrize(
    ("chapter", "expected_lines"),
    [
        ("# Roadmap\n\n- [Base](base.md) extra words\n- [Top](top.md)\n", "line 3"),
        ("# Roadmap\n\n- See [Base](base.md)\n- [Top](top.md)\n", "line 3"),
        ("# Roadmap\n\n- [Base\n  label](base.md)\n- [Top](top.md)\n", "line 3"),
        ("# Roadmap\n\n- [Base](\n  base.md)\n- [Top](top.md)\n", "line 3"),
        ("# Roadmap\n\n1. [Base](base.md)\n- [Top](top.md)\n", "line 3"),
        ("# Roadmap\n\n- [Base](base.md) and [Top](top.md)\n", "line 3"),
        ("# Roadmap\n\n- [Base][b]\n- [Top](top.md)\n\n[b]: base.md\n", "line 3"),
        ("# Roadmap\n\n- Outer\n    - [Base](base.md) note\n- [Top](top.md)\n", "line 4"),
        ("---\ntracks_lean: true\n---\n\n# Roadmap\n\n- [Base](base.md) note\n1. [Top](top.md)\n", "lines 7, 8"),
        ("# Roadmap\n\n- Overview\n\n    [Base](base.md)\n- [Top](top.md)\n", "line 5"),
        ("# Roadmap\n\n> - [Base](base.md)\n\n- [Top](top.md)\n", "line 3"),
        ("# Roadmap\n\n- See [Base](#base)\n- [Top](top.md)\n", "line 3"),
    ],
)
def test_unplaced_statement_linked_in_list_item_warns_in_check_and_render(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], chapter: str, expected_lines: str
) -> None:
    project = _vault(tmp_path, chapter=chapter)
    blueprint = project / "blueprint"
    expected = f'roadmap: {expected_lines}: {_UNPLACED_PREFIX}"Other statements"{_PLACEMENT_RULE}'

    assert main(["check", str(blueprint)]) == 0
    out = capsys.readouterr().out
    assert f"warning: {expected}" in out
    assert _unplaced_warnings(publication_issues(load_graph(blueprint), blueprint)) == [expected]
    report = render_site(blueprint, tmp_path / "out", lean_root=project)
    assert _unplaced_warnings(report.warnings) == [expected]


def test_unplaced_statement_in_subchapter_reports_subchapter_id(tmp_path: Path) -> None:
    project = _vault(
        tmp_path,
        chapter="# Roadmap\n\n- [Base](base.md)\n- [Top](top.md)\n- [Chapter](ch/README.md)\n",
        extra_nodes={
            "ch/README.md": "# Chapter\n\n1. [Leaf](leaf.md)\n",
            "ch/leaf.md": "---\ndeclaration: lemma\n---\n\n# Leaf\n\nA planned leaf.\n",
        },
    )
    blueprint = project / "blueprint"
    expected = f'ch: line 3: {_UNPLACED_PREFIX}"Other statements"{_PLACEMENT_RULE}'
    assert _unplaced_warnings(publication_issues(load_graph(blueprint), blueprint)) == [expected]
    assert _unplaced_warnings(render_site(blueprint, tmp_path / "out", lean_root=project).warnings) == [expected]


def test_unplaced_module_catalog_and_mixed_fallback_wording(tmp_path: Path) -> None:
    catalog_node = (
        "---\ncatalog: module\n---\n\n# Mod\n\nModule catalog.\n\n## Sources\n\n- [Src](../coverage/README.md)\n"
    )
    only_cat = _vault(
        tmp_path / "cat",
        chapter="# Roadmap\n\n- [Base](base.md)\n- [Top](top.md)\n1. [Mod](mod.md)\n",
        extra_nodes={"mod.md": catalog_node},
    )
    report = render_site(only_cat / "blueprint", tmp_path / "out-cat", lean_root=only_cat)
    assert _unplaced_warnings(report.warnings) == [
        f'roadmap: line 5: {_UNPLACED_PREFIX}"Module inventories"{_PLACEMENT_RULE}'
    ]

    mixed = _vault(
        tmp_path / "mix",
        chapter="# Roadmap\n\n1. [Base](base.md)\n- [Top](top.md)\n1. [Mod](mod.md)\n",
        extra_nodes={"mod.md": catalog_node},
    )
    report = render_site(mixed / "blueprint", tmp_path / "out-mix", lean_root=mixed)
    assert _unplaced_warnings(report.warnings) == [
        f'roadmap: lines 3, 5: {_UNPLACED_PREFIX}"Other statements" or "Module inventories"{_PLACEMENT_RULE}'
    ]


@pytest.mark.parametrize(
    "chapter",
    [
        "# Roadmap\n\n- [Base](base.md)\n* [Top](top.md)\n",
        "# Roadmap\n\n+ [Base](base.md)\n- [Top](top.md)\n",
        # Already placed leaf mentioned again in a list item.
        "# Roadmap\n\n- [Base](base.md)\n- [Top](top.md)\n- See [Base](base.md) again.\n",
        # Prose paragraph link is not a list item.
        "# Roadmap\n\nSee [Base](base.md) and [Top](top.md).\n",
        # Code span, fenced code, and comment are ignored.
        "# Roadmap\n\n- `[Base](base.md)`\n- <!-- [Top](top.md) -->\n\n```\n- [Base](base.md)\n```\n",
        # Glued list directly under text is paragraph text, not an <li>.
        "# Roadmap\n\nIntro:\n- [Base](base.md) note\n- [Top](top.md) note\n",
        # Link to another chapter's leaf does not warn for this chapter.
        "# Roadmap\n\n- [Base](base.md)\n- [Top](top.md)\n- [Sub](sub/other.md) note\n",
    ],
)
def test_non_applicable_chapter_links_do_not_warn(tmp_path: Path, chapter: str) -> None:
    extra = {}
    if "sub/other.md" in chapter:
        extra["sub/README.md"] = "# Sub\n\n- [Other](other.md)\n"
        extra["sub/other.md"] = "# Other\n\nAnother chapter's leaf.\n"
    project = _vault(tmp_path, chapter=chapter, extra_nodes=extra)
    blueprint = project / "blueprint"
    assert _unplaced_warnings(publication_issues(load_graph(blueprint), blueprint)) == []
    assert _unplaced_warnings(render_site(blueprint, tmp_path / "out", lean_root=project).warnings) == []


def test_unplaced_list_item_warning_skips_page_shown_as_typed(tmp_path: Path) -> None:
    project = _vault(
        tmp_path,
        chapter="# Roadmap\n\n<script>alert(1)</script>\n\n1. [Base](base.md)\n- [Top](top.md)\n",
    )
    blueprint = project / "blueprint"
    assert _unplaced_warnings(publication_issues(load_graph(blueprint), blueprint)) == []
    assert _unplaced_warnings(render_site(blueprint, tmp_path / "out", lean_root=project).warnings) == []


@pytest.mark.parametrize(
    "readme",
    [
        "# Overview\n\nFirst sentence. Second sentence.\n\n- [Roadmap](roadmap/README.md)\n",
        "# Overview\n\nFirst paragraph.\n\nSecond paragraph.\n\n- [Roadmap](roadmap/README.md)\n",
        "# Overview\n\n<script>alert(1)</script>\n\nFirst sentence. Second sentence.\n",
    ],
)
def test_landing_page_warns_when_lead_drops_text(tmp_path: Path, readme: str) -> None:
    project = _vault(tmp_path, readme=readme)
    report = render_site(project / "blueprint", tmp_path / "out", lean_root=project)
    assert _lead_warnings(report.warnings) == [_DROPPED_LEAD]


@pytest.mark.parametrize(
    "readme",
    [
        "# Overview\n\nOne sentence summarizing the project.\n\n- [Roadmap](roadmap/README.md)\n",
        "# Overview\n\nOne sentence without a trailing period\n\n- [Roadmap](roadmap/README.md)\n",
        "# Overview\n\nWhat is this project?\n\n- [Roadmap](roadmap/README.md)\n",
        "# Overview\n\nA short formalization!\n\n- [Roadmap](roadmap/README.md)\n",
        "# Overview\n\nNotes on Ch. 1, e.g. groups, following J. S. Milne.\n\n- [Roadmap](roadmap/README.md)\n",
        "# Overview\n\nOne sentence with trailing spaces.   \n\n- [Roadmap](roadmap/README.md)\n",
        "# Overview\n\n- [Roadmap](roadmap/README.md)\n",
    ],
)
def test_landing_page_stays_quiet_when_whole_lead_is_shown(tmp_path: Path, readme: str) -> None:
    project = _vault(tmp_path, readme=readme)
    report = render_site(project / "blueprint", tmp_path / "out", lean_root=project)
    assert _lead_warnings(report.warnings) == []


def test_landing_page_stays_quiet_when_tracks_lean_is_false(tmp_path: Path) -> None:
    project = _vault(
        tmp_path,
        readme="# Overview\n\nFirst sentence. Second sentence.\n\n- [Roadmap](roadmap/README.md)\n",
        chapter="---\ntracks_lean: false\n---\n\n# Roadmap\n\n- [Base](base.md)\n- [Top](top.md)\n",
    )
    report = render_site(project / "blueprint", tmp_path / "out", lean_root=project)
    assert _lead_warnings(report.warnings) == []


def test_templates_and_format_doc_state_placement_and_lead_rules(repo_root: Path) -> None:
    readme_template = (repo_root / "autoform_cli/templates/blueprint/README.md").read_text(encoding="utf-8")
    assert "a sentence on what the project formalizes" in readme_template
    assert "a sentence or two" not in readme_template

    roadmap_template = (repo_root / "autoform_cli/templates/blueprint/roadmap/README.md").read_text(encoding="utf-8")
    assert "standalone bullet item\n     (`-`, `*` or `+`) on one line holds just its link." in roadmap_template
    assert "where they are first used" not in roadmap_template

    format_doc = (repo_root / "autoform_cli/reference/blueprint-format.md").read_text(encoding="utf-8")
    assert "only a standalone\nbullet (`-`, `*` or `+`) on one line holding just the link places a leaf" in format_doc
