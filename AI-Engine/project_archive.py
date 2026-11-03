"""Portable, validated project archive; videos are referenced by hash, never embedded."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import zipfile

ALLOWED = {"sketch.json", "spatial_graph.json", "door_review.json", "merge_undo.json", "revisit_review.json"}
MAX_FILE = 10 * 1024 * 1024


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def create_archive(destination, *, video_sha256, spatial_memory_enabled, files):
    if not isinstance(video_sha256, str) or len(video_sha256) != 64 or any(c not in "0123456789abcdef" for c in video_sha256):
        raise ValueError("Valid lowercase SHA-256 required")
    if type(spatial_memory_enabled) is not bool:
        raise ValueError("Spatial memory setting must be boolean")
    if not isinstance(files, dict) or "sketch.json" not in files or not set(files) <= ALLOWED:
        raise ValueError("Unknown or missing project components")
    blobs = {}
    for name, content in files.items():
        if not isinstance(content, dict):
            raise ValueError("Component must be JSON object")
        if name != "sketch.json" and content.get("source_video_sha256") != video_sha256:
            raise ValueError("Component video hash mismatch: " + name)
        if name == "sketch.json" and content.get("source_video_sha256") not in (None, video_sha256):
            raise ValueError("Sketch video hash mismatch")
        data = _json_bytes(content)
        if len(data) > MAX_FILE:
            raise ValueError("Component too large")
        blobs[name] = data
    manifest = {"schema_version": 1, "source_video_sha256": video_sha256,
                "spatial_memory_enabled": spatial_memory_enabled,
                "files": {name: _sha(data) for name, data in sorted(blobs.items())},
                "video_embedded": False, "coordinate_system": "schematic_unscaled"}
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".project-", suffix=".tmp", dir=destination.parent)
    os.close(fd)
    try:
        with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json", _json_bytes(manifest))
            for name, data in sorted(blobs.items()):
                z.writestr(name, data)
        os.replace(temp, destination)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    return manifest


def read_archive(path):
    with zipfile.ZipFile(path) as z:
        members = z.infolist()
        names = [m.filename for m in members]
        if len(names) != len(set(names)) or "manifest.json" not in names or any(n not in ALLOWED | {"manifest.json"} for n in names):
            raise ValueError("Unexpected or duplicate archive member")
        if any(m.file_size > MAX_FILE or m.is_dir() for m in members):
            raise ValueError("Archive member too large or invalid")
        manifest = json.loads(z.read("manifest.json"))
        if manifest.get("schema_version") != 1 or manifest.get("video_embedded") is not False:
            raise ValueError("Unsupported project manifest")
        digest = manifest.get("source_video_sha256")
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("Invalid video hash")
        if type(manifest.get("spatial_memory_enabled")) is not bool:
            raise ValueError("Invalid spatial memory setting")
        expected = manifest.get("files")
        if not isinstance(expected, dict) or "sketch.json" not in expected or set(expected) != set(names) - {"manifest.json"}:
            raise ValueError("Missing or extra project components")
        files = {}
        for name, expected_hash in expected.items():
            blob = z.read(name)
            if _sha(blob) != expected_hash:
                raise ValueError("Component integrity mismatch: " + name)
            obj = json.loads(blob)
            if not isinstance(obj, dict) or (name != "sketch.json" and obj.get("source_video_sha256") != digest):
                raise ValueError("Component source mismatch")
            if name == "sketch.json" and obj.get("source_video_sha256") not in (None, digest):
                raise ValueError("Sketch source mismatch")
            files[name] = obj
        return manifest, files


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    pack = sub.add_parser("pack")
    pack.add_argument("output")
    pack.add_argument("--video-sha256", required=True)
    pack.add_argument("--spatial-memory", choices=["on", "off"], default="on")
    for name in sorted(ALLOWED):
        pack.add_argument("--" + name.removesuffix(".json").replace("_", "-"))
    unpack = sub.add_parser("unpack")
    unpack.add_argument("archive")
    unpack.add_argument("output_dir")
    inspect = sub.add_parser("inspect")
    inspect.add_argument("archive")
    args = parser.parse_args()
    if args.command == "unpack":
        manifest, files = read_archive(args.archive)
        target = Path(args.output_dir)
        target.mkdir(parents=True, exist_ok=True)
        for name, content in files.items():
            (target / name).write_bytes(_json_bytes(content))
        (target / "manifest.json").write_bytes(_json_bytes(manifest))
        print(json.dumps({"manifest": manifest, "components": sorted(files)}, ensure_ascii=False))
    elif args.command == "inspect":
        manifest, files = read_archive(args.archive)
        print(json.dumps({"manifest": manifest, "components": sorted(files)}, ensure_ascii=False))
    else:
        files = {}
        for name in ALLOWED:
            p = getattr(args, name.removesuffix(".json"))
            if p:
                files[name] = json.loads(Path(p).read_text(encoding="utf-8"))
        manifest = create_archive(args.output, video_sha256=args.video_sha256,
                                  spatial_memory_enabled=args.spatial_memory == "on", files=files)
        print(json.dumps(manifest, ensure_ascii=False))


if __name__ == "__main__":
    main()
