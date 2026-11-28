"""Basic tests for ctx.py. Run: py test_ctx.py"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ctx

SAMPLE_PY = '''
import os
from typing import List

X = 5
Y: int = 3


class Base:
    pass


class Foo(Base):
    """A foo."""

    @staticmethod
    def bar(x: int, y: str = "a") -> bool:
        return True

    def baz(self, *args, **kw):
        pass


def top(a, b=2) -> List[int]:
    return []
'''


def test_python_analysis():
    info = ctx.analyze_python(SAMPLE_PY)
    assert "os" in info["imports"]
    assert "typing.{List}" in info["imports"]
    assert info["constants"]["X"] == "5"
    assert info["constants"]["Y"] == "3"
    foo = [c for c in info["classes"] if c["name"] == "Foo"][0]
    assert foo["bases"] == ["Base"]
    assert foo["doc"] == "A foo."
    bar = [m for m in foo["methods"] if m["name"] == "bar"][0]
    assert bar["sig"] == "def bar(x: int, y: str='a') -> bool"
    assert bar["kind"] == "staticmethod"
    baz = [m for m in foo["methods"] if m["name"] == "baz"][0]
    assert baz["sig"] == "def baz(self, *args, **kw)"
    top = info["functions"][0]
    assert top["sig"] == "def top(a, b=2) -> List[int]"


def test_generic_analysis():
    js = 'import { x } from "y";\nconst f = (a) => a;\nexport class C {}\n'
    info = ctx.analyze_generic(js)
    assert info["imports"] == ["y"]
    assert [f["name"] for f in info["functions"]] == ["f"]
    assert [c["name"] for c in info["classes"]] == ["C"]


def test_report_and_render():
    rep = ctx.build_report(os.path.dirname(os.path.abspath(__file__)))
    assert rep["file_count"] >= 1
    assert any(f["path"] == "ctx.py" for f in rep["files"])
    text = ctx.render_text(rep)
    assert "TREE" in text
    parsed = json.loads(json.dumps(rep))
    assert parsed["root"] == rep["root"]


if __name__ == "__main__":
    test_python_analysis()
    test_generic_analysis()
    test_report_and_render()
    print("all tests passed")
