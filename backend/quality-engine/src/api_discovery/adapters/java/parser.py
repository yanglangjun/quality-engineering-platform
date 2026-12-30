"""Tree-sitter based Java source parser; parses text and never executes target code."""
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from tree_sitter import Node
from tree_sitter_language_pack import get_parser


@dataclass(frozen=True, slots=True)
class JavaSource:
    path: Path
    content: bytes
    root: Node

    def text(self, node: Node) -> str:
        return self.content[node.start_byte:node.end_byte].decode("utf-8", errors="replace")

    def line(self, node: Node) -> int:
        return node.start_point.row + 1


class JavaParser:
    def __init__(self) -> None:
        self._parser = get_parser("java")

    def parse_file(self, path: Path) -> JavaSource:
        source_path = Path(path)
        content = source_path.read_bytes()
        tree = self._parser.parse(content)
        return JavaSource(source_path, content, tree.root_node)

    def parse_bytes(self, content: bytes, path: Path = Path("<memory>")) -> JavaSource:
        tree = self._parser.parse(content)
        return JavaSource(Path(path), content, tree.root_node)


def walk(node: Node) -> Iterable[Node]:
    yield node
    for child in node.children:
        yield from walk(child)


def descendants(node: Node, *types: str) -> list[Node]:
    accepted = set(types)
    return [item for item in walk(node) if item.type in accepted]


def annotation_nodes(node: Node) -> list[Node]:
    return descendants(node, "annotation", "marker_annotation")
