import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "stage.py"
STAMP = "20261223072600"
IGNORED = ("__pycache__", ".pytest_cache", ".ruff_cache", "dist", ".venv")


def workspace(tmp_path, version="0.1.0"):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    shutil.copy(SCRIPT, scripts / "stage.py")
    package = tmp_path / "demo-package"
    package.mkdir()
    (package / "pyproject.toml").write_text(
        f'[project]\nname = "demo-package"\nversion = "{version}"\n'
    )
    (package / "mod.py").write_text("VALUE = 1\n")
    (package / "mod.pyc").write_bytes(b"compiled")
    for name in IGNORED:
        ignored = package / name
        ignored.mkdir()
        (ignored / "keep-out").write_text("no\n")
    return tmp_path


def run_stage(root, *args):
    return subprocess.run(
        [sys.executable, str(root / "scripts" / "stage.py"), *args],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )


def test_stage_stamps_a_copy_and_leaves_the_checkout(tmp_path):
    root = workspace(tmp_path)
    result = run_stage(root, "demo-package", STAMP)
    assert result.returncode == 0
    assert result.stdout == f"0.1.{STAMP}\n"
    staged = (root / "build" / "stage" / "demo-package" / "pyproject.toml").read_text()
    assert f'version = "0.1.{STAMP}"' in staged
    source = (root / "demo-package" / "pyproject.toml").read_text()
    assert 'version = "0.1.0"' in source
    assert (root / "build" / "stage" / "demo-package" / "mod.py").is_file()


def test_stage_skips_cache_and_build_dirs(tmp_path):
    root = workspace(tmp_path)
    result = run_stage(root, "demo-package", STAMP)
    assert result.returncode == 0
    staged = root / "build" / "stage" / "demo-package"
    assert not (staged / "mod.pyc").exists()
    for name in IGNORED:
        assert not (staged / name).exists()


def test_stage_rejects_a_bad_stamp(tmp_path):
    root = workspace(tmp_path)
    result = run_stage(root, "demo-package", "20261223")
    assert result.returncode == 1
    assert "Invalid version stamp 20261223." in result.stderr
    assert not (root / "build" / "stage" / "demo-package").exists()


def test_stage_rejects_a_missing_package(tmp_path):
    root = workspace(tmp_path)
    result = run_stage(root, "missing-package", STAMP)
    assert result.returncode == 1
    assert "Missing" in result.stderr
    assert "missing-package/pyproject.toml" in result.stderr


def test_stage_requires_a_package_and_a_stamp(tmp_path):
    root = workspace(tmp_path)
    missing = run_stage(root)
    assert missing.returncode != 0
    assert "usage:" in missing.stderr
    one_arg = run_stage(root, "demo-package")
    assert one_arg.returncode != 0
    assert "usage:" in one_arg.stderr
