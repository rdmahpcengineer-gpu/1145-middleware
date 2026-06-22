"""Constitution guard: the middleware publishes NOTHING to AppSync. The seam is one-way (SE-1).

We check the *code*, not prose — every module legitimately mentions "AppSync" in comments to
explain the boundary. So we walk the AST and fail if any module actually imports an AppSync/GraphQL
client or constructs a ``boto3.client("appsync")``.
"""

from __future__ import annotations

import ast
import pathlib

SRC = pathlib.Path(__file__).resolve().parent.parent / "src"

FORBIDDEN_IMPORT_TOKENS = ("appsync", "graphql", "gql")
FORBIDDEN_BOTO_SERVICES = {"appsync"}


def _offenders_in(path: pathlib.Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    out: list[str] = []
    for node in ast.walk(tree):
        # Imports of an AppSync/GraphQL client.
        if isinstance(node, ast.Import):
            for alias in node.names:
                if any(tok in alias.name.lower() for tok in FORBIDDEN_IMPORT_TOKENS):
                    out.append(f"{path}: import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            mod = (node.module or "").lower()
            if any(tok in mod for tok in FORBIDDEN_IMPORT_TOKENS):
                out.append(f"{path}: from {node.module} import ...")
        # boto3.client("appsync") / boto3.client('appsync')
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr == "client" and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and str(first.value).lower() in FORBIDDEN_BOTO_SERVICES:
                    out.append(f"{path}: boto3.client({first.value!r})")
    return out


def test_no_appsync_or_graphql_client_in_source():
    offenders: list[str] = []
    for path in SRC.rglob("*.py"):
        offenders.extend(_offenders_in(path))
    assert not offenders, "AppSync/GraphQL client must never appear in middleware:\n" + "\n".join(offenders)
