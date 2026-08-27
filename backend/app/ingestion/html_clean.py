from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from bs4 import BeautifulSoup, NavigableString, Tag


REMOVE_SELECTORS = (
    "script",
    "style",
    "nav",
    "header",
    "footer",
    "aside",
    ".mw-editsection",
    ".navbox",
    ".metadata",
    ".noprint",
    ".reference",
    "[role='navigation']",
    ".vector-menu",
    ".mw-jump-link",
)


@dataclass
class CleanSection:
    heading: str
    level: int
    paragraphs: list[str] = field(default_factory=list)
    lists: list[str] = field(default_factory=list)
    tables: list[str] = field(default_factory=list)
    references: list[str] = field(default_factory=list)


def _strip_noise(soup: BeautifulSoup) -> None:
    for selector in REMOVE_SELECTORS:
        for node in soup.select(selector):
            node.decompose()
    for tag in soup.find_all(["button", "input", "iframe", "noscript"]):
        tag.decompose()


def _text_from_node(node: Tag | NavigableString) -> str:
    if isinstance(node, NavigableString):
        return str(node).strip()
    parts: list[str] = []
    for child in node.children:
        if isinstance(child, NavigableString):
            text = str(child).strip()
            if text:
                parts.append(text)
        elif isinstance(child, Tag):
            if child.name in {"script", "style"}:
                continue
            parts.append(_text_from_node(child))
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def _extract_list_items(list_tag: Tag) -> list[str]:
    items: list[str] = []
    for li in list_tag.find_all("li", recursive=False):
        text = _text_from_node(li)
        if text:
            items.append(text)
    return items


def _extract_table(table_tag: Tag) -> str:
    rows: list[str] = []
    for row in table_tag.find_all("tr"):
        cells = [_text_from_node(cell) for cell in row.find_all(["th", "td"])]
        cells = [c for c in cells if c]
        if cells:
            rows.append(" | ".join(cells))
    return "\n".join(rows)


def _extract_references(root: Tag) -> list[str]:
    refs: list[str] = []
    for ref in root.select("sup.reference, span.reference, ol.references li"):
        text = _text_from_node(ref)
        if text:
            refs.append(text)
    return refs


def clean_html(html: str, title: str | None = None) -> tuple[str, list[CleanSection]]:
    """Parse HTML, remove chrome, and return flat text plus heading sections."""
    soup = BeautifulSoup(html, "lxml")
    _strip_noise(soup)
    body = soup.body or soup
    page_title = title or _text_from_node(soup.find("h1") or soup.title or "") or "Untitled"

    sections: list[CleanSection] = []
    current = CleanSection(heading=page_title, level=1)
    flat_parts: list[str] = [page_title]

    for element in body.descendants:
        if not isinstance(element, Tag):
            continue
        if element.name in {f"h{i}" for i in range(1, 7)}:
            if current.paragraphs or current.lists or current.tables:
                sections.append(current)
            level = int(element.name[1])
            heading = _text_from_node(element)
            current = CleanSection(heading=heading, level=level)
            flat_parts.append(heading)
        elif element.name == "p" and element.parent == body or element.find_parent(["article", "main", "div", "section"]):
            if element.name != "p":
                continue
            parent_names = [p.name for p in element.parents]
            if "table" in parent_names or "li" in parent_names:
                continue
            text = _text_from_node(element)
            if text:
                current.paragraphs.append(text)
                flat_parts.append(text)
        elif element.name in {"ul", "ol"} and element.find_parent(["ul", "ol"]) is None:
            for item in _extract_list_items(element):
                current.lists.append(f"- {item}")
                flat_parts.append(f"- {item}")
        elif element.name == "table" and element.find_parent("table") is None:
            table_text = _extract_table(element)
            if table_text:
                current.tables.append(table_text)
                flat_parts.append(table_text)

    current.references = _extract_references(body)
    if current.paragraphs or current.lists or current.tables or current.references:
        sections.append(current)

    flat_text = "\n\n".join(part for part in flat_parts if part)
    if not sections:
        sections = [CleanSection(heading=page_title, level=1, paragraphs=[flat_text] if flat_text else [])]
    return flat_text, sections


def sections_to_dicts(sections: list[CleanSection], title: str) -> list[dict[str, Any]]:
    """Convert cleaned sections to chunking-friendly dicts."""
    result: list[dict[str, Any]] = []
    path_stack: list[str] = [title]
    for section in sections:
        while len(path_stack) > section.level:
            path_stack.pop()
        if section.level <= len(path_stack):
            path_stack = path_stack[: section.level - 1]
        path_stack.append(section.heading)
        body_parts = section.paragraphs + section.lists + section.tables
        if section.references:
            body_parts.append("References: " + "; ".join(section.references[:20]))
        text = "\n\n".join(body_parts).strip()
        if not text:
            continue
        result.append(
            {
                "heading": section.heading,
                "section_path": list(path_stack),
                "text": text,
            }
        )
    return result
