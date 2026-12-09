"""Exercise filesystem/planning logic with small data records, never Blender."""

import hashlib
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]


class Record:
    """A hashable stand-in for the ID attributes read by the planning code."""

    def __init__(self, **attributes):
        self.__dict__.update(attributes)


class IDs(dict):
    def __iter__(self):
        return iter(self.values())


@pytest.fixture
def core(monkeypatch):
    fake_bpy = SimpleNamespace(
        path=SimpleNamespace(abspath=lambda value, **kwargs: value),
        app=SimpleNamespace(background=True),
    )
    monkeypatch.setitem(sys.modules, "bpy", fake_bpy)
    spec = importlib.util.spec_from_file_location("test_branch_core", ROOT / "texture_branch/core.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def scene(core, tmp_path):
    """Only the read-only planner runs; these files are not real Blender assets."""
    source = tmp_path / "source.blend"
    source.write_bytes(b"original scene bytes")
    originals = tmp_path / "originals"
    replacements = tmp_path / "replacements"
    originals.mkdir()
    replacements.mkdir()
    for tile in (1001, 1003):
        (originals / f"Inlay.{tile}.png").write_bytes(f"original {tile}".encode())
        (replacements / f"Inlay.{tile}.png").write_bytes(f"replacement {tile}".encode())
    image = Record(
        name="Inlay", filepath=str(originals / "Inlay.<UDIM>.png"),
        source="TILED", library=None, packed_file=None, packed_files=[],
        tiles=[SimpleNamespace(number=1001), SimpleNamespace(number=1003)],
        is_dirty=False,
    )
    tree = Record(nodes=[Record(name="Texture", type="TEX_IMAGE", image=image)])
    material = Record(name="Ceramic", use_nodes=True, node_tree=tree)
    obj = Record(
        name="Vessel", type="MESH", data=Record(),
        material_slots=[SimpleNamespace(material=material)],
        modifiers=[], particle_systems=[], instance_type="NONE", instance_collection=None,
    )
    core.bpy.data = SimpleNamespace(
        filepath=str(source), objects=IDs({obj.name: obj}),
        user_map=lambda **kwargs: {},
    )
    return SimpleNamespace(source=source, originals=originals, replacements=replacements, image=image)


def review(core, scene):
    return core.plan("OBJECT", "Vessel", str(scene.replacements))


def test_sha_and_canonical_json(core, tmp_path):
    path = tmp_path / "bytes.bin"
    content = b"\x00\xff\r\n" * 300_000
    path.write_bytes(content)
    assert core._sha(path) == hashlib.sha256(content).hexdigest()
    assert core._canon({"b": [1, "纹理"], "a": True}) == '{"a":true,"b":[1,"纹理"]}'.encode()
    assert core._canon({"a": 1, "b": 2}) == core._canon({"b": 2, "a": 1})


def test_tiles_preserve_declared_sparse_ids(core, tmp_path):
    assert core._tiles(tmp_path / "Inlay.<UDIM>.png", [1001, 1003]) == [
        tmp_path / "Inlay.1001.png", tmp_path / "Inlay.1003.png",
    ]
    assert core._tiles(tmp_path / "BaseColor.png", []) == [tmp_path / "BaseColor.png"]


def test_inventory_keeps_duplicate_candidates_under_casefolded_name(core, tmp_path):
    paths = []
    for directory, filename in (("supplier-b", "BASECOLOR.PNG"), ("supplier-a", "BaseColor.png")):
        parent = tmp_path / directory
        parent.mkdir()
        path = parent / filename
        path.write_bytes(b"texture")
        paths.append(path)
    assert core._inventory(tmp_path) == {"basecolor.png": sorted(paths)}


def test_plan_requires_only_declared_tiles_and_hashes_both_sets(core, scene):
    result = review(core, scene)
    assert result["ok"]
    assert result["blockers"] == []
    row = result["images"][0]
    assert row["status"] == "READY"
    assert row["tiles"] == [1001, 1003]
    assert row["candidate_details"][0]["missing_tiles"] == []
    assert row["source_hashes"] == {
        f"Inlay.{tile}.png": hashlib.sha256(f"original {tile}".encode()).hexdigest()
        for tile in (1001, 1003)
    }
    assert row["replacement_hashes"] == {
        f"Inlay.{tile}.png": hashlib.sha256(f"replacement {tile}".encode()).hexdigest()
        for tile in (1001, 1003)
    }


def test_missing_tile_blocks_whole_plan(core, scene):
    (scene.replacements / "Inlay.1003.png").unlink()
    result = review(core, scene)
    assert not result["ok"]
    row = result["images"][0]
    assert row["status"] == "INCOMPLETE_UDIM"
    assert row["candidate_details"][0]["missing_tiles"] == [1003]
    assert row["replacement_hashes"] == {}


def test_tile_excluded_from_inventory_cannot_complete_candidate(core, scene, monkeypatch):
    """Portable regression: a filtered-out tile must never re-enter via is_file()."""
    first = scene.replacements / "Inlay.1001.png"
    monkeypatch.setattr(core, "_inventory", lambda root: {first.name.casefold(): [first]})
    result = review(core, scene)
    assert not result["ok"]
    row = result["images"][0]
    assert row["status"] == "INCOMPLETE_UDIM"
    assert row["candidate_details"][0]["missing_tiles"] == [1003]
    assert row["replacement_hashes"] == {}


def test_symlink_tile_outside_root_cannot_complete_candidate(core, scene, tmp_path):
    tile = scene.replacements / "Inlay.1003.png"
    tile.unlink()
    outside = tmp_path / "outside.png"
    outside.write_bytes(b"outside the reviewed directory")
    try:
        tile.symlink_to(outside)
    except OSError as exc:
        pytest.skip(f"Creating symlinks is unavailable on this host: {exc}")
    assert "inlay.1003.png" not in core._inventory(scene.replacements)
    result = review(core, scene)
    assert not result["ok"]
    row = result["images"][0]
    assert row["status"] == "INCOMPLETE_UDIM"
    assert row["candidate_details"][0]["missing_tiles"] == [1003]
    assert row["replacement_hashes"] == {}


def test_duplicate_candidates_need_explicit_choice(core, scene):
    alternative = scene.replacements / "supplier"
    alternative.mkdir()
    for tile in (1001, 1003):
        (alternative / f"Inlay.{tile}.png").write_bytes(b"alternative")
    blocked = review(core, scene)
    assert not blocked["ok"]
    assert blocked["images"][0]["status"] == "AMBIGUOUS"
    chosen = str(alternative / "Inlay.<UDIM>.png")
    ready = core.plan("OBJECT", "Vessel", str(scene.replacements), {"Inlay": chosen})
    assert ready["ok"]
    assert ready["images"][0]["chosen"] == chosen


def test_out_of_scope_choice_blocks_plan(core, scene):
    result = core.plan("OBJECT", "Vessel", str(scene.replacements), {"Unknown": "/unused"})
    assert not result["ok"]
    assert "Overrides refer to out-of-scope images: Unknown" in result["blockers"]


@pytest.mark.parametrize("overrides", [[], {"Inlay": None}, {1: "candidate"}])
def test_override_types_are_validated(core, scene, overrides):
    with pytest.raises(ValueError, match="Overrides must map"):
        core.plan("OBJECT", "Vessel", str(scene.replacements), overrides)


def test_fresh_review_is_accepted(core, scene):
    previous = review(core, scene)
    assert core._fresh(previous) == previous


@pytest.mark.parametrize("changed", ["source", "originals", "replacements"])
def test_changed_file_invalidates_review(core, scene, changed):
    previous = review(core, scene)
    path = getattr(scene, changed)
    if changed != "source":
        path /= "Inlay.1001.png"
    path.write_bytes(b"changed after preview")
    with pytest.raises(ValueError, match="Stale review"):
        core._fresh(previous)


def test_new_blocker_invalidates_review(core, scene):
    previous = review(core, scene)
    (scene.replacements / "Inlay.1001.png").unlink()
    with pytest.raises(ValueError, match="Review blocked.*INCOMPLETE_UDIM"):
        core._fresh(previous)


@pytest.mark.parametrize("previous", [None, [], {}, {"schema": 2}])
def test_invalid_review_schema_is_rejected(core, previous):
    with pytest.raises(ValueError, match="Invalid review"):
        core._fresh(previous)
