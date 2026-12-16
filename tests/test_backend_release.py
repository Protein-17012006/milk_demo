"""The Lambda zips: each one holds every module its handler needs and imports by itself, as in AWS."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import backend_release

ROOT = Path(__file__).resolve().parents[1]


def _working_tree() -> dict[str, bytes]:
    return {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in (ROOT / "backend").rglob("*.py")}


@pytest.mark.parametrize("zip_name", sorted(backend_release.LAMBDAS))
def test_the_handler_imports_from_the_zip_alone(zip_name, tmp_path):
    path = tmp_path / zip_name
    path.write_bytes(backend_release.package(_working_tree(), say=lambda _: None)[zip_name])
    code = f"import sys; sys.path.insert(0, {str(path)!r}); import handler; print(handler.lambda_handler.__name__)"
    env = {**os.environ, "AWS_DEFAULT_REGION": "ap-southeast-1"}
    # -I: neither the repo nor PYTHONPATH can lend a module the zip lacks
    run = subprocess.run([sys.executable, "-I", "-c", code], cwd=tmp_path, env=env, capture_output=True, text=True)
    assert run.stdout.strip() == "lambda_handler", run.stderr


def test_a_module_reached_only_through_another_is_packaged():
    sources = {
        "backend/api/handler.py": b"import api_x\n",
        "backend/api/api_x.py": b"from shared import y\n",
        "backend/shared.py": b"import boto3\ny = 1\n",
        "backend/other.py": b"",
        "backend/ingest/handler.py": b"",
    }
    assert list(backend_release.lambda_files(sources, "api")) == ["api_x.py", "handler.py", "shared.py"]


def test_the_same_files_give_the_same_zip():
    files = backend_release.lambda_files(_working_tree(), "ingest")
    assert backend_release.zipped(files) == backend_release.zipped(dict(files))
