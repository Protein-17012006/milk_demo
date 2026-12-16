"""scripts/code_map.py: the map agents read before they open a file."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import code_map


def test_outline_gives_line_ranges_of_functions_and_methods():
    text = 'def a():\n    """Does a."""\n    return 1\n\n\nclass B:\n    def c(self):\n        pass\n'
    assert [" ".join(row.split()) for row in code_map.outline("x.py", text)] == [
        "1-3 a # Does a.",
        "6-8 class B",
        "7-8 c",
    ]


def test_a_typescript_file_gives_its_head_comment_and_exports():
    text = '"use client";\n\n// One line\n// and another. More.\nimport x from "y";\nexport function f() {}\nexport type T = 1;\n'
    assert code_map.about("x.ts", text) == "One line and another."
    assert [" ".join(row.split()) for row in code_map.outline("x.ts", text)] == ["6 function f", "7 type T"]


def test_every_python_module_of_the_map_says_what_it_is(capsys):
    code_map.main(["backend", "ops", "server/milk", "training", "scripts"])
    silent = [line for line in capsys.readouterr().out.splitlines() if line.endswith("] ")]
    assert [line for line in silent if "__init__" not in line] == []
