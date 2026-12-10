"""Receipt verification uses ordinary file bytes and never imports Blender."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from scripts import receipt


SCRIPT = Path(receipt.__file__).resolve()


@pytest.fixture
def branch_pair(tmp_path):
    source = tmp_path / "original scene.blend"
    source.write_bytes(b"original scene bytes\x00\xff")
    output = tmp_path / "client scene.blend"
    output.write_bytes(b"branch scene bytes\x01\xfe")
    data = {
        "schema": 1,
        "source": source.name,
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "output": output.name,
        "output_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    }
    path = output.with_suffix(".branch.json")
    path.write_text(json.dumps(data), encoding="utf-8")
    return path, data, source, output


def run_cli(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)],
        capture_output=True, text=True, check=False, encoding="utf-8",
    )


def test_default_output_is_compatible(branch_pair):
    path, data, _, _ = branch_pair
    done = run_cli(path)
    assert done.returncode == 0
    assert done.stdout == (
        f"Source and branch verified {data['source_sha256']} {data['output_sha256']}\n"
    )
    assert done.stderr == ""


def test_json_verification_is_one_parseable_object(branch_pair):
    path, data, _, _ = branch_pair
    before = path.read_bytes()
    done = run_cli(path, "--json")
    assert done.returncode == 0
    assert done.stderr == ""
    assert json.loads(done.stdout) == {**data, "verified": True, "restored_as": None}
    assert path.read_bytes() == before


@pytest.mark.parametrize("json_output", [False, True])
def test_restore_original_bytes_without_changing_inputs(branch_pair, json_output):
    path, data, source, output = branch_pair
    before = {p: p.read_bytes() for p in (path, source, output)}
    restored = path.parent / "recovered original.blend"
    args = [path, "--restore-as", restored]
    if json_output:
        args.append("--json")
    done = run_cli(*args)
    assert done.returncode == 0
    assert done.stderr == ""
    assert restored.read_bytes() == before[source]
    assert {p: p.read_bytes() for p in before} == before
    assert not list(path.parent.glob(".restore-*"))
    if json_output:
        assert json.loads(done.stdout) == {
            **data, "verified": True, "restored_as": restored.name,
        }
    else:
        assert done.stdout.endswith(f"Recovered original bytes to {restored.name}\n")


@pytest.mark.parametrize("field", ["source_sha256", "output_sha256"])
def test_conflicting_duplicate_hash_is_rejected_before_recovery(branch_pair, field):
    path, data, _, _ = branch_pair
    wrong = {**data, field: "0" * 64}
    # The old parser silently used the final value and verified this ambiguous receipt.
    body = json.dumps(wrong)[:-1] + f', "{field}": "{data[field]}"' + "}"
    path.write_text(body, encoding="utf-8")
    restored = path.parent / "restored.blend"
    done = run_cli(path, "--restore-as", restored, "--json")
    assert done.returncode == 1
    assert done.stdout == ""
    assert f"Duplicate JSON key: {field}" in done.stderr
    assert "Traceback" not in done.stderr
    assert not restored.exists()
    assert not list(path.parent.glob(".restore-*"))


def test_nested_duplicate_keys_are_rejected(branch_pair):
    path, data, _, _ = branch_pair
    body = json.dumps(data)[:-1] + ', "reverse": {"images": [], "images": []}}'
    path.write_text(body, encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate JSON key: images"):
        receipt.main([str(path)])


@pytest.mark.parametrize("schema", [None, 0, 2, True, 1.0, "1"])
def test_unknown_or_wrong_type_schema_is_rejected(branch_pair, schema):
    path, data, _, _ = branch_pair
    path.write_text(json.dumps({**data, "schema": schema}), encoding="utf-8")
    restored = path.parent / "restored.blend"
    done = run_cli(path, "--restore-as", restored)
    assert done.returncode == 1
    assert done.stdout == ""
    assert "Unsupported receipt schema" in done.stderr
    assert not restored.exists()


def test_missing_schema_is_rejected(branch_pair):
    path, data, _, _ = branch_pair
    del data["schema"]
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported receipt schema"):
        receipt.main([str(path)])


@pytest.mark.parametrize("value", [[], None, "receipt", 1])
def test_top_level_must_be_an_object(branch_pair, value):
    path, _, _, _ = branch_pair
    path.write_text(json.dumps(value), encoding="utf-8")
    done = run_cli(path)
    assert done.returncode == 1
    assert done.stdout == ""
    assert "Receipt must be a JSON object" in done.stderr
    assert "Traceback" not in done.stderr


@pytest.mark.parametrize("scene_index", [2, 3])
def test_tampered_scene_blocks_recovery(branch_pair, scene_index):
    path, _, _, _ = branch_pair
    branch_pair[scene_index].write_bytes(b"modified since receipt")
    restored = path.parent / "restored.blend"
    done = run_cli(path, "--json", "--restore-as", restored)
    assert done.returncode == 1
    assert done.stdout == ""
    assert "checksum mismatch or file missing" in done.stderr
    assert not restored.exists()


@pytest.mark.parametrize("scene_index", [2, 3])
def test_missing_scene_is_rejected(branch_pair, scene_index):
    path, _, _, _ = branch_pair
    branch_pair[scene_index].unlink()
    with pytest.raises(ValueError, match="checksum mismatch or file missing"):
        receipt.main([str(path)])


@pytest.mark.parametrize("name", ["../source.blend", r"..\source.blend", "C:source.blend", "/source.blend", "source\x00.blend", "source.txt", None])
def test_receipt_scene_names_must_be_safe_siblings(branch_pair, name):
    path, data, _, _ = branch_pair
    path.write_text(json.dumps({**data, "source": name}), encoding="utf-8")
    with pytest.raises(ValueError, match="Unexpected receipt filename"):
        receipt.main([str(path)])


def test_receipt_must_match_branch_name(branch_pair):
    path, _, _, _ = branch_pair
    wrong = path.with_name("different.branch.json")
    path.rename(wrong)
    with pytest.raises(ValueError, match="Receipt belongs beside the named branch"):
        receipt.main([str(wrong)])


def test_existing_recovery_destination_is_not_overwritten(branch_pair):
    path, _, _, _ = branch_pair
    restored = path.parent / "restored.blend"
    restored.write_bytes(b"preserve existing file")
    with pytest.raises(ValueError, match="NEW sibling"):
        receipt.main([str(path), "--restore-as", str(restored)])
    assert restored.read_bytes() == b"preserve existing file"
    assert not list(path.parent.glob(".restore-*"))


@pytest.mark.parametrize("name", ["restored.txt", "subdir/restored.blend"])
def test_recovery_requires_new_sibling_blend(branch_pair, name):
    path, _, _, _ = branch_pair
    restored = path.parent / name
    restored.parent.mkdir(exist_ok=True)
    with pytest.raises(ValueError, match="NEW sibling"):
        receipt.main([str(path), "--restore-as", str(restored)])
    assert not restored.exists()


def test_failed_publish_cleans_up_stage_and_preserves_other_file(branch_pair, monkeypatch):
    path, _, _, _ = branch_pair
    restored = path.parent / "restored.blend"

    def concurrent_create(stage, destination):
        destination.write_bytes(b"created by another process")
        raise FileExistsError("Destination created after validation")

    monkeypatch.setattr(receipt.os, "link", concurrent_create)
    with pytest.raises(FileExistsError):
        receipt.main([str(path), "--restore-as", str(restored)])
    assert restored.read_bytes() == b"created by another process"
    assert not list(path.parent.glob(".restore-*"))


def test_source_change_during_copy_discards_stage(branch_pair, monkeypatch):
    path, _, _, _ = branch_pair
    restored = path.parent / "restored.blend"

    def corrupt_copy(source, destination):
        destination.write_bytes(b"source changed after verification")

    monkeypatch.setattr(receipt.shutil, "copyfile", corrupt_copy)
    with pytest.raises(ValueError, match="Source changed during recovery"):
        receipt.main([str(path), "--restore-as", str(restored)])
    assert not restored.exists()
    assert not list(path.parent.glob(".restore-*"))


def test_missing_receipt_is_rejected(tmp_path):
    done = run_cli(tmp_path / "missing.branch.json", "--json")
    assert done.returncode == 1
    assert done.stdout == ""
    assert "Receipt must be a regular file" in done.stderr


def test_malformed_json_has_clean_cli_failure(branch_pair):
    path, _, _, _ = branch_pair
    path.write_text("{malformed", encoding="utf-8")
    done = run_cli(path, "--json")
    assert done.returncode == 1
    assert done.stdout == ""
    assert "Traceback" not in done.stderr
