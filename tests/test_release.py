"""Check the release numbering, metadata and manual install layout."""

import json
import struct
from shutil import copytree
from zipfile import ZipFile

import pytest

from scripts.release import COMPONENT, ROOT, build, next_version


@pytest.mark.parametrize(
    ("tags", "bump", "expected"),
    [
        ([], "minor", "0.01"),
        ([], "major", "1.00"),
        (["0.01"], "minor", "0.02"),
        (["0.09"], "minor", "0.10"),
        (["0.10", "0.98"], "minor", "0.99"),
        (["0.99"], "minor", "1.00"),
        (["1.00"], "minor", "1.01"),
        (["1.01"], "major", "2.00"),
        (["1.99", "1.01"], "major", "2.00"),
        (["10.01", "9.99", "v11.00", "12.0", "13.00-beta", "1.1.0"], "minor", "10.02"),
    ],
)
def test_next_version(tags, bump, expected):
    assert next_version(tags, bump) == expected


def test_install_archive(tmp_path):
    copytree(ROOT / COMPONENT, tmp_path / COMPONENT)
    (tmp_path / "LICENSE").write_bytes((ROOT / "LICENSE").read_bytes())
    folder = tmp_path / COMPONENT
    (folder / ".DS_Store").touch()
    (folder / "__pycache__").mkdir(exist_ok=True)
    (folder / "__pycache__/cached.pyc").touch()
    version = json.loads((folder / "manifest.json").read_text())["version"]
    path = build(tmp_path, version)
    assert path.name == f"national-grid-ma-{version}.zip"
    with ZipFile(path) as archive:
        names = archive.namelist()
        assert all(name.startswith(f"{COMPONENT}/") for name in names)
        assert all(
            "__pycache__" not in name and ".DS_Store" not in name for name in names
        )
        for file in (
            "__init__.py",
            "frontend/panel.js",
            "translations/en.json",
            "LICENSE",
        ):
            assert f"{COMPONENT}/{file}" in names
        for theme in ("", "dark_"):
            for kind in ("icon", "logo"):
                for suffix in ("", "@2x"):
                    png = archive.read(f"{COMPONENT}/brand/{theme}{kind}{suffix}.png")
                    assert png.startswith(b"\x89PNG\r\n\x1a\n")
                    width, height = struct.unpack(">II", png[16:24])
                    assert height == (512 if suffix else 256)
                    if kind == "icon":
                        assert width == height
                    else:
                        assert width > height
        assert (
            json.loads(archive.read(f"{COMPONENT}/manifest.json"))["version"] == version
        )
    with pytest.raises(ValueError, match="do not match"):
        build(tmp_path, next_version([version], "minor"))
    with pytest.raises(ValueError, match="bare release"):
        build(tmp_path, "v0.01")
