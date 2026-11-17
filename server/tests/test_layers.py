"""Keeps the layering honest: each layer may only import the layers listed for it.

controllers -> services -> repositories -> MongoDB, as in Java or Node. A controller never touches
a repository or a model; a repository never knows about HTTP.
"""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent / "kaabil"

ALLOWED: dict[str, set[str]] = {
    "controllers": {"controllers", "core", "dto", "shared", "services"},
    "services": {"services", "repositories", "models", "dto", "shared", "core", "integrations", "vector"},
    "repositories": {"repositories", "models", "shared", "core", "vector"},
    "dto": {"dto", "shared"},
    "models": {"models", "shared"},
    "integrations": {"integrations", "shared"},
    "shared": {"shared"},
    "core": {"core", "shared"},
    "vector": {"vector", "shared"},
}


def kaabil_imports(path: Path) -> set[str]:
    """The top-level kaabil layers a file imports, e.g. {"dto", "core"}."""
    layers = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names = []
        if isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module]
        elif isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        for name in names:
            parts = name.split(".")
            if parts[0] == "kaabil" and len(parts) > 1:
                layers.add(parts[1])
    return layers


def test_every_layer_folder_has_rules() -> None:
    folders = {p.name for p in ROOT.iterdir() if p.is_dir() and not p.name.startswith("__")}
    assert folders == set(ALLOWED), "add the new folder to ALLOWED with the layers it may import"


@pytest.mark.parametrize("layer", sorted(ALLOWED))
def test_layer_imports_only_what_it_may(layer: str) -> None:
    for path in sorted((ROOT / layer).rglob("*.py")):
        bad = kaabil_imports(path) - ALLOWED[layer]
        assert not bad, (
            f"{path.relative_to(ROOT)} imports {sorted(bad)}; {layer} may only use {sorted(ALLOWED[layer])}"
        )
