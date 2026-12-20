"""Write assets/anchor/studio-v1/manifest.json from the baked pack files.

Usage (from the repo root):
    python3 anchor/bob/kit/lib/make_manifest.py

The manifest lists every file in the pack except manifest.json itself, with its
SHA-256 and measured byte size.  bob.script_sha256 is the SHA-256 of the sorted
source scripts (anchors/*.pipe, sets/*.pipe, shots/vertical/*/*.pipe,
lib/assemble_shots.py), each hashed together with its relative path.
"""
from hashlib import sha256
import json
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
REPO = KIT.parents[2]
PACK = REPO / "assets" / "anchor" / "studio-v1"

SHOTS = [
    ("a_monitor_push", "a", "monitor_wall", "push_in"),
    ("a_desk_pan", "a", "desk_a", "pan"),
    ("b_monitor_pan", "b", "monitor_wall", "pan"),
    ("b_desk_static", "b", "desk_a", "static"),
]


def file_entry(path: Path, base: Path) -> dict:
    data = path.read_bytes()
    return {"name": path.relative_to(base).as_posix(),
            "sha256": sha256(data).hexdigest(), "bytes": len(data)}


def script_files() -> list[Path]:
    files = sorted((KIT / "anchors").glob("*.pipe"))
    files += sorted((KIT / "sets").glob("*.pipe"))
    files += sorted((KIT / "shots" / "vertical").glob("*/*.pipe"))
    files.append(KIT / "lib" / "assemble_shots.py")
    return files


def main() -> None:
    h = sha256()
    for path in script_files():
        rel = path.relative_to(KIT).as_posix()
        h.update(rel.encode("utf-8") + b"\0" + path.read_bytes())
    combined = h.hexdigest()

    shots = []
    for shot_id, anchor, studio, camera in SHOTS:
        states = {}
        for state in ("closed", "mid", "open"):
            rel = f"vertical/{shot_id}/{state}.mp4"
            if not (PACK / rel).exists():
                raise SystemExit(f"missing pack file: {rel}")
            states[state] = rel
        shots.append({
            "id": shot_id, "anchor": anchor, "studio": studio, "camera": camera,
            "aspect": "vertical", "width": 720, "height": 1280, "fps": 30, "frames": 60,
            "states": states, "poster": f"vertical/{shot_id}/poster.png",
            "screen_quad": None,
        })

    files = [file_entry(p, PACK) for p in sorted(PACK.rglob("*")) if p.is_file()
             and p.name != "manifest.json"]
    manifest = {
        "id": "studio-v1",
        "bob": {
            "version": "0.1.10",
            "commit": "unknown (bob 0.1.10 binary exposes no commit)",
            "licence": "unknown (bob 0.1.10 binary declares no licence metadata; generated assets own)",
            "script_sha256": combined,
        },
        "created": "2026-12-20",
        "poster": "poster.png",
        "anchors": {
            "a": {"label": "წამყვანი A", "voice": "anchor"},
            "b": {"label": "წამყვანი B", "voice": "clear"},
        },
        "shots": shots,
        "files": files,
        "licence": "own",
        "credit": None,
    }
    (PACK / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("combined script_sha256:", combined)
    for path in script_files():
        print(sha256(path.read_bytes()).hexdigest(), path.relative_to(KIT).as_posix())


if __name__ == "__main__":
    main()
