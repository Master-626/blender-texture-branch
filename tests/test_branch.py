"""CLI JSON and file-handling tests; bpy and planning are explicitly mocked."""

import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def branch(monkeypatch):
    fake_bpy = SimpleNamespace(path=SimpleNamespace(abspath=str), app=SimpleNamespace(background=True))
    monkeypatch.setitem(sys.modules, "bpy", fake_bpy)
    core_spec = importlib.util.spec_from_file_location("test_cli_core", ROOT / "texture_branch/core.py")
    core = importlib.util.module_from_spec(core_spec)
    core_spec.loader.exec_module(core)
    package = ModuleType("texture_branch")
    package.core = core
    monkeypatch.setitem(sys.modules, "texture_branch", package)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    spec = importlib.util.spec_from_file_location("test_branch_cli", ROOT / "scripts/branch.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_load_accepts_utf8_bom_and_unicode(branch, tmp_path):
    path = tmp_path / "choices.json"
    expected = {"纹理": "C:/textures/finish.png"}
    path.write_text(json.dumps(expected, ensure_ascii=False), encoding="utf-8-sig")
    assert branch.load(path) == expected


@pytest.mark.parametrize("text", ['{"image":"a","image":"b"}', '{"scope":{"name":"a","name":"b"}}'])
def test_load_rejects_duplicate_keys_at_any_depth(branch, tmp_path, text):
    path = tmp_path / "review.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        branch.load(path)


def test_load_rejects_invalid_json(branch, tmp_path):
    path = tmp_path / "review.json"
    path.write_text('{"scope":}', encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        branch.load(path)


def test_plan_writes_blocked_diagnostics_before_raising(branch, tmp_path, monkeypatch, capsys):
    result = {
        "ok": False, "fingerprint": "test-fingerprint", "blockers": ["tile missing"],
        "images": [{"image": "Inlay", "status": "INCOMPLETE_UDIM", "other_objects": []}],
    }
    monkeypatch.setattr(branch.core, "plan", lambda *args: result)
    output = tmp_path / "blocked.json"
    with pytest.raises(ValueError, match="Review written; cannot apply: tile missing"):
        branch.main(["plan", "--scope", "OBJECT", "--name", "Vessel", "--root", str(tmp_path), "--out", str(output)])
    assert json.loads(output.read_text(encoding="utf-8")) == result
    assert "REVIEW BLOCKED" in capsys.readouterr().out


def test_plan_preserves_existing_review(branch, tmp_path, monkeypatch):
    monkeypatch.setattr(branch.core, "plan", lambda *args: {})
    output = tmp_path / "review.json"
    output.write_text("keep this review", encoding="utf-8")
    with pytest.raises(FileExistsError):
        branch.main(["plan", "--scope", "OBJECT", "--name", "Vessel", "--root", str(tmp_path), "--out", str(output)])
    assert output.read_text(encoding="utf-8") == "keep this review"


def test_plan_passes_explicit_choices_to_engine(branch, tmp_path, monkeypatch):
    choices = {"Inlay": str(tmp_path / "Inlay.<UDIM>.png")}
    choices_file = tmp_path / "choices.json"
    choices_file.write_text(json.dumps(choices), encoding="utf-8")
    received = []

    def plan(*args):
        received.append(args)
        return {"ok": True, "fingerprint": "test", "images": [], "blockers": []}

    monkeypatch.setattr(branch.core, "plan", plan)
    branch.main([
        "plan", "--scope", "OBJECT", "--name", "Vessel", "--root", str(tmp_path),
        "--choices", str(choices_file), "--out", str(tmp_path / "review.json"),
    ])
    assert received == [("OBJECT", "Vessel", str(tmp_path.resolve()), choices)]


def test_apply_refuses_dangling_output_symlink_before_worker(branch, tmp_path, monkeypatch):
    source = tmp_path / "source.blend"
    source.write_bytes(b"source")
    plan_file = tmp_path / "review.json"
    plan_file.write_text("{}", encoding="utf-8")
    target = tmp_path / "unrequested.blend"
    alias = tmp_path / "requested.blend"
    try:
        alias.symlink_to(target)
    except OSError as exc:
        pytest.skip(f"Creating symlinks is unavailable on this host: {exc}")
    monkeypatch.setattr(branch.core, "_fresh", lambda previous: {"source": str(source)})

    def unexpected_worker(*args, **kwargs):
        pytest.fail("The symlink must be rejected before starting a Blender worker")

    branch.core.bpy.app.binary_path = "unused-blender"
    monkeypatch.setattr(branch.core.subprocess, "run", unexpected_worker)
    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        branch.main(["apply", "--plan", str(plan_file), "--out", str(alias)])
    assert alias.is_symlink()
    assert not target.exists()
    assert not target.with_suffix(".branch.json").exists()
