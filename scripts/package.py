import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

root = Path(__file__).resolve().parents[1]
entries = [
    root / "main.py", root / "plugin.json", root / "package.json", root / "LICENSE",
    root / "README.md", root / "dist/index.js",
] + sorted((root / "py_modules/deckmate").glob("*.py")) + sorted((root / "docs").glob("*.md"))


def write_entry(bundle, name, content):
    info = ZipInfo("DeckMate/" + name)
    info.external_attr = 0o100644 << 16
    bundle.writestr(info, content, compress_type=ZIP_DEFLATED, compresslevel=9)


def frontend_licenses():
    lock = json.loads((root / "package-lock.json").read_text(encoding="utf-8"))
    for path, metadata in sorted(lock["packages"].items()):
        if not path or metadata.get("dev"):
            continue
        package = root / path
        for file in sorted(package.iterdir()):
            if file.is_file() and file.name.lower().startswith(("license", "licence", "copying", "notice")):
                yield f"licenses/{path.replace('node_modules/', '')}/{file.name}", file.read_bytes()


def whisper_files():
    binary = root / "build/whisper/whisper-cli"
    if binary.is_file():
        yield "bin/whisper-cli", binary.read_bytes()
        yield "licenses/whisper.cpp/LICENSE", binary.with_name("LICENSE").read_bytes()


assert json.loads((root / "plugin.json").read_text())["name"] == "DeckMate"
target_dir = root / "release"
target_dir.mkdir(exist_ok=True)
target = target_dir / "DeckMate.zip"
temporary = target.with_suffix(".tmp")
try:
    with ZipFile(temporary, "w") as bundle:
        for path in entries:
            write_entry(bundle, path.relative_to(root).as_posix(), path.read_bytes())
        for name, content in frontend_licenses():
            write_entry(bundle, name, content)
        for name, content in whisper_files():
            write_entry(bundle, name, content)
    with ZipFile(temporary) as bundle:
        assert bundle.testzip() is None
        assert bundle.namelist().count("DeckMate/plugin.json") == 1
    temporary.replace(target)
finally:
    temporary.unlink(missing_ok=True)
digest = hashlib.sha256(target.read_bytes()).hexdigest()
target.with_suffix(".zip.sha256").write_text(f"{digest}  {target.name}\n", encoding="ascii")
print(f"{target} ({target.stat().st_size:,} bytes)\nSHA-256 {digest}")
