"""Prepare the integration manifest and the installable release archive."""

import argparse
import json
import re
import subprocess
from collections.abc import Iterable
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = Path("custom_components/national_grid_ma")
TAG = re.compile(r"(0|[1-9][0-9]*)\.([0-9]{2})")
REQUIRED = {
    "__init__.py",
    "brand/icon.png",
    "brand/icon@2x.png",
    "brand/logo.png",
    "brand/logo@2x.png",
    "brand/dark_icon.png",
    "brand/dark_icon@2x.png",
    "brand/dark_logo.png",
    "brand/dark_logo@2x.png",
    "config_flow.py",
    "frontend/panel.css",
    "frontend/panel.js",
    "frontend/vendor/leaflet.css",
    "frontend/vendor/leaflet.js",
    "frontend/vendor/leaflet.LICENSE",
    "manifest.json",
    "translations/en.json",
}


def next_version(tags: Iterable[str], bump: str) -> str:
    """Count hundredths as integers so 0.09, 0.10 and 0.99 sort correctly."""
    current = max(
        (int(m[1]) * 100 + int(m[2]) for tag in tags if (m := TAG.fullmatch(tag))),
        default=0,
    )
    if bump == "major":
        return f"{current // 100 + 1}.00"
    if bump != "minor":
        raise ValueError(f"Unknown release type: {bump}")
    major, minor = divmod(current + 1, 100)
    return f"{major}.{minor:02}"


def build(root: Path, version: str) -> Path:
    """Create a ZIP that extracts directly into the HA configuration directory."""
    if not TAG.fullmatch(version):
        raise ValueError(
            f"Expected a bare release number such as 0.01, got {version!r}"
        )
    folder = root / COMPONENT
    manifest = json.loads((folder / "manifest.json").read_text())
    if manifest["domain"] != folder.name or manifest["version"] != version:
        raise ValueError("Release and manifest do not match")
    files = {
        p.relative_to(folder).as_posix(): p
        for p in folder.rglob("*")
        if p.is_file()
        and not p.is_symlink()
        and not any(
            part.startswith((".", "__pycache__"))
            for part in p.relative_to(folder).parts
        )
        and p.suffix not in {".pyc", ".pyo"}
    }
    if missing := REQUIRED - files.keys():
        raise ValueError(f"Missing component files: {sorted(missing)}")
    files["LICENSE"] = root / "LICENSE"
    target = root / "dist" / f"national-grid-ma-{version}.zip"
    target.parent.mkdir(exist_ok=True)
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        for name, source in sorted(files.items()):
            archive.write(source, COMPONENT / name)
    with ZipFile(target) as archive:
        if bad_file := archive.testzip():
            raise ValueError(f"Corrupt ZIP member: {bad_file}")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bump",
        choices=["minor", "major"],
        help="Update the manifest from Git tags before packaging",
    )
    args = parser.parse_args()
    path = ROOT / COMPONENT / "manifest.json"
    manifest = json.loads(path.read_text())
    version = manifest["version"]
    if args.bump:
        tags = subprocess.check_output(["git", "tag", "--list"], cwd=ROOT, text=True)
        version = next_version(tags.splitlines(), args.bump)
        manifest["version"] = version
        path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    build(ROOT, version)
    print(version)


if __name__ == "__main__":
    main()
