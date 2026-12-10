"""Exercise release packaging with tiny, synthetic files and no Blender."""

import hashlib
import importlib.util
import stat
import zipfile
from pathlib import Path

import pytest


@pytest.fixture
def package(tmp_path, monkeypatch):
    script = Path(__file__).resolve().parents[1] / "scripts" / "package.py"
    spec = importlib.util.spec_from_file_location("package_under_test", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    root = tmp_path / "source"
    root.mkdir()
    monkeypatch.setattr(module, "ROOT", root)
    return module


@pytest.fixture
def release_tree(package):
    files = {
        "LICENSE": b"Test license\r\n",
        "LICENSE-ASSETS.md": b"Synthetic fixtures\r\n",
        "README.md": b"# Test release\r\n",
        "docs/.nojekyll": b"\r\n",
        "docs/media/cover.png": b"synthetic PNG\x00\r\n",
        "examples/atlas/README.md": b"Synthetic Atlas\r\n",
        "examples/atlas/source.blend": b"synthetic BLENDER\x00\r\n",
        "pyproject.toml": b"[tool.pytest.ini_options]\r\ntestpaths = ['tests']\r\n",
        "scripts/make_atlas.py": b"# Synthetic fixture generator\r\n",
        "tests/test_sample.py": b"def test_sample():\r\n    assert True\r\n",
        "texture_branch/__init__.py": b"# Synthetic extension\r\n",
        "texture_branch/blender_manifest.toml": b"id = 'texture_branch'\r\n",
    }
    names = sorted([*files, "release-files.txt"])
    files["release-files.txt"] = ("\n".join(names) + "\n").encode("utf-8")
    for name, content in files.items():
        path = package.ROOT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return files


def test_build_routes_members_and_writes_independent_checksums(
    package, release_tree, tmp_path, capsys
):
    output = tmp_path / "release"
    package.build(output)
    version = package.VER
    source_name = f"blender-texture-branch-{version}-source.zip"
    extension_name = f"texture_branch-{version}.zip"
    fixture_name = f"atlas-fixture-{version}.zip"
    assert {path.name for path in output.iterdir()} == {
        source_name,
        extension_name,
        fixture_name,
        "SHA256SUMS.txt",
    }

    sums = (output / "SHA256SUMS.txt").read_text(encoding="ascii")
    expected_sums = "".join(
        f"{hashlib.sha256((output / name).read_bytes()).hexdigest()}  {name}\n"
        for name in sorted([source_name, extension_name, fixture_name])
    )
    assert sums == expected_sums
    assert capsys.readouterr().out == sums

    with zipfile.ZipFile(output / source_name) as archive:
        prefix = f"blender-texture-branch-{version}/"
        assert archive.namelist() == [prefix + name for name in sorted(release_tree)]
        assert archive.read(prefix + "README.md") == b"# Test release\n"
        assert archive.read(prefix + "pyproject.toml") == release_tree[
            "pyproject.toml"
        ].replace(b"\r\n", b"\n")
        assert archive.read(prefix + "docs/.nojekyll") == b"\n"
        assert archive.read(prefix + "examples/atlas/source.blend") == release_tree[
            "examples/atlas/source.blend"
        ]
        assert archive.read(prefix + "docs/media/cover.png") == release_tree[
            "docs/media/cover.png"
        ]
        assert archive.testzip() is None

    with zipfile.ZipFile(output / extension_name) as archive:
        assert archive.namelist() == ["LICENSE", "__init__.py", "blender_manifest.toml"]
        assert archive.read("__init__.py") == b"# Synthetic extension\n"
        assert archive.read("LICENSE") == b"Test license\n"

    with zipfile.ZipFile(output / fixture_name) as archive:
        assert archive.namelist() == [
            "LICENSE",
            "LICENSE-ASSETS.md",
            "atlas/README.md",
            "atlas/source.blend",
            "scripts/make_atlas.py",
        ]
        assert archive.read("atlas/source.blend") == release_tree[
            "examples/atlas/source.blend"
        ]


def test_build_is_byte_reproducible_and_fixes_zip_metadata(
    package, release_tree, tmp_path
):
    first, second = tmp_path / "first", tmp_path / "second"
    package.build(first)
    package.build(second)
    for path in first.iterdir():
        assert path.read_bytes() == (second / path.name).read_bytes()
        if path.suffix == ".zip":
            with zipfile.ZipFile(path) as archive:
                assert archive.namelist() == sorted(archive.namelist())
                for info in archive.infolist():
                    assert info.date_time == (2020, 1, 1, 0, 0, 0)
                    assert info.create_system == 3
                    assert info.external_attr >> 16 == stat.S_IFREG | 0o644


def test_build_does_not_clobber_existing_destination(package, release_tree, tmp_path):
    output = tmp_path / "release"
    output.mkdir()
    marker = output / "keep.txt"
    marker.write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError, match="new release directory"):
        package.build(output)
    assert list(output.iterdir()) == [marker]
    assert marker.read_text(encoding="utf-8") == "keep"


@pytest.mark.parametrize("names", [["LICENSE", "LICENSE"], ["README.md", "LICENSE"]])
def test_build_rejects_duplicate_or_unsorted_manifest(
    package, release_tree, tmp_path, names
):
    (package.ROOT / "release-files.txt").write_text(
        "\n".join(names) + "\n", encoding="utf-8"
    )
    output = tmp_path / "release"
    with pytest.raises(ValueError, match="unique and sorted"):
        package.build(output)
    assert not output.exists()


@pytest.mark.parametrize("name", ["../outside.py", "missing.py", "README.md/../LICENSE"])
def test_build_rejects_unsafe_or_missing_members(
    package, release_tree, tmp_path, name
):
    (tmp_path / "outside.py").write_text("# Outside the source tree", encoding="utf-8")
    (package.ROOT / "release-files.txt").write_text(name + "\n", encoding="utf-8")
    output = tmp_path / "release"
    with pytest.raises(ValueError):
        package.build(output)
    assert not output.exists()


def test_build_rejects_symlink_members(package, release_tree, tmp_path):
    link = package.ROOT / "alias.md"
    try:
        link.symlink_to(package.ROOT / "README.md")
    except (OSError, NotImplementedError) as error:
        pytest.skip(f"Creating symlinks is unavailable: {error}")
    names = sorted([*release_tree, "alias.md"])
    (package.ROOT / "release-files.txt").write_text(
        "\n".join(names) + "\n", encoding="utf-8"
    )
    output = tmp_path / "release"
    with pytest.raises(ValueError, match="alias.md"):
        package.build(output)
    assert not output.exists()


def test_build_cleans_staging_after_unknown_file_type(
    package, release_tree, tmp_path
):
    (package.ROOT / "unreviewed.xyz").write_bytes(b"unknown")
    names = sorted([*release_tree, "unreviewed.xyz"])
    (package.ROOT / "release-files.txt").write_text(
        "\n".join(names) + "\n", encoding="utf-8"
    )
    output_parent = tmp_path / "dist"
    with pytest.raises(ValueError, match="Unreviewed file type"):
        package.build(output_parent / "release")
    assert output_parent.is_dir()
    assert list(output_parent.iterdir()) == []


def test_zipit_refuses_existing_archive(package, tmp_path):
    archive = tmp_path / "existing.zip"
    original = b"leave existing bytes untouched"
    archive.write_bytes(original)
    with pytest.raises(FileExistsError):
        package.zipit(archive, [("new.txt", b"new")])
    assert archive.read_bytes() == original
