import argparse
import sys
import threading
import webbrowser

from .core import (
    HOME,
    Path,
    blender,
    get,
    ingest,
    json,
    pack,
    search,
    shutil,
    story,
    validate,
)
from .golden import compare, seed
from .semantic import tag


def run():
    p = argparse.ArgumentParser(prog="motionlib")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve").add_argument("--no-browser", action="store_true")
    sub.add_parser("demo")
    sub.add_parser("doctor")
    sub.add_parser("modes")
    sub.add_parser("backends")
    a = sub.add_parser("catalog")
    cat = a.add_subparsers(dest="catalog_cmd", required=True)
    cat.add_parser("build").add_argument(
        "root", type=Path, nargs="?", default=Path("library")
    )
    a = cat.add_parser("search")
    a.add_argument("query", nargs="?", default="")
    a.add_argument("--index", type=Path, default=Path("library/index.json"))
    a = cat.add_parser("show")
    a.add_argument("id")
    a.add_argument("--index", type=Path, default=Path("library/index.json"))
    a = sub.add_parser("people")
    a.add_argument("file", type=Path)
    a.add_argument("--limit", type=int, default=3)
    a.add_argument("--no-bytetrack", action="store_true")
    a = sub.add_parser("multiview")
    a.add_argument("calibration", type=Path)
    a.add_argument("ids", nargs="+")
    a = sub.add_parser("clip")
    a.add_argument("id")
    a.add_argument("mapping", type=Path)
    a.add_argument("actor")
    a.add_argument("line")
    a = sub.add_parser("retarget")
    a.add_argument("id")
    a.add_argument("profile", type=Path)
    sub.add_parser("install").add_argument("file", type=Path)
    sub.add_parser("index").add_argument("folder", type=Path)
    sub.add_parser("search").add_argument("query", nargs="?", default="")
    a = sub.add_parser("import")
    a.add_argument("file", type=Path)
    for k in ["hands", "face", "camera", "planar", "fast", "fingers", "contacts-3d", "ik"]:
        a.add_argument("--" + k, action="store_true", dest=k.replace("-", "_"))
    a.add_argument("--mode", choices=["fast", "quality", "production"])
    a.add_argument("--backend", choices=["mediapipe", "spatial", "rtmw3d", "auto", "tram", "coreml"])
    a.add_argument("--roi", nargs=4, type=float)
    a = sub.add_parser("compare-models")
    a.add_argument("file", type=Path)
    a.add_argument("--out", type=Path)
    a = sub.add_parser("compare")
    a.add_argument("reference", type=Path)
    a.add_argument("result", type=Path)
    a = sub.add_parser("acceptance")
    a.add_argument("id")
    a = sub.add_parser("storypipe-bundle")
    a.add_argument("id")
    a.add_argument("actor")
    a.add_argument("line")
    a.add_argument("--mapping", type=Path)
    a.add_argument("--pose")
    a.add_argument("--out", type=Path)
    a = sub.add_parser("anime-check")
    a.add_argument("file", type=Path)
    a = sub.add_parser("models")
    models_sub = a.add_subparsers(dest="models_cmd", required=True)
    models_sub.add_parser("download").add_argument(
        "name", choices=["rtmw3d", "rtmpose"]
    )
    for cmd in ["validate", "export", "storypipe", "tag", "community"]:
        a = sub.add_parser(cmd)
        a.add_argument("id")
        if cmd == "export":
            a.add_argument("out", type=Path)
        if cmd == "tag":
            a.add_argument(
                "--send-six-frames-to-openrouter",
                action="store_true",
                help="Force OpenRouter cloud tagging (sends six frames)",
            )
            a.add_argument(
                "--local",
                action="store_true",
                help="Force local Ollama even if OPENROUTER_API_KEY is set",
            )
        if cmd == "storypipe":
            a.add_argument("actor")
            a.add_argument("line")
            a.add_argument("value")
            a.add_argument("--channel", default="pose")
        if cmd == "community":
            a.add_argument("out", type=Path)
            a.add_argument("--license", required=True, choices=["CC0-1.0", "CC-BY-4.0"])
            a.add_argument("--credit", required=True)
            a.add_argument("--rights-confirmed", action="store_true", required=True)
    args = p.parse_args()
    cmd = args.cmd
    if cmd == "modes":
        from .modes import list_modes

        return list_modes()
    if cmd == "backends":
        from .adapters import available_backends

        return available_backends()
    if cmd == "catalog":
        from .catalog import build_index, search_index, write_index

        if args.catalog_cmd == "build":
            return write_index(args.root)
        idx = json.loads(Path(args.index).read_text(encoding="utf8"))
        if args.catalog_cmd == "search":
            return search_index(idx, args.query)
        hits = [a for a in idx.get("assets") or [] if a.get("id") == args.id]
        if not hits:
            raise ValueError("Unbekannte Motion im Katalog")
        return hits[0]
    if cmd == "models":
        from .adapters.rtmw3d_adapter import download_rtmpose

        download_rtmpose()
        return dict(status="ok", model="rtmpose-m.onnx")
    if cmd == "compare-models":
        from .compare_models import compare_video

        return compare_video(args.file, out=args.out)
    if cmd == "anime-check":
        from .anime import detect_anime_style

        return detect_anime_style(args.file)
    if cmd == "acceptance":
        from .acceptance import (
            FAIL,
            NOT_TESTED,
            applicability_from_validation,
            evaluate,
            from_validation,
        )
        from .core import read

        path = get(args.id)
        q = read(path / "validation.json")
        result = evaluate(
            {"package_valid": True},
            from_validation(q),
            applicability=applicability_from_validation(q),
        )
        # Fail-closed CLI: FAIL → exit 1; NOT_TESTED → exit 2 (incomplete, not PASS)
        if result.get("status") == FAIL:
            print(json.dumps(result, ensure_ascii=False, indent=2))
            sys.exit(1)
        if result.get("status") == NOT_TESTED:
            print(json.dumps(result, ensure_ascii=False, indent=2))
            sys.exit(2)
        return result
    if cmd == "storypipe-bundle":
        from .storypipe import export_katulu_bundle

        return export_katulu_bundle(
            args.id,
            args.actor,
            args.line,
            mapping=args.mapping,
            pose_value=args.pose,
            out_dir=args.out,
        )
    if cmd in ["install", "index"]:
        from .community import index, install

        return install(args.file) if cmd == "install" else index(args.folder)
    if cmd == "multiview":
        from .multiview import reconstruct

        return reconstruct(args.calibration, args.ids)
    if cmd == "people":
        from .people import people

        return people(args.file, args.limit, bytetrack=not args.no_bytetrack)
    if cmd == "clip":
        from .retarget import clip, read

        return clip(get(args.id), read(args.mapping), args.actor, args.line)
    if cmd == "retarget":
        from .retarget import project, read

        return project(get(args.id), read(args.profile))
    if cmd == "serve":
        import uvicorn

        if not args.no_browser:
            threading.Timer(1, lambda: webbrowser.open("http://127.0.0.1:8765")).start()
        return uvicorn.run(
            "motionlib.web:app", host="127.0.0.1", port=8765, proxy_headers=False
        )
    if cmd == "demo":
        seed()
        return list(search("Demo"))
    if cmd == "doctor":
        import os

        import cv2
        import mediapipe

        from .adapters import available_backends
        from .modes import list_modes

        try:
            from importlib.metadata import version as pkg_version

            ver = pkg_version("motionlib-studio")
        except Exception:
            from motionlib import __version__ as ver

        from .semantic import tagging_status

        return dict(
            home=str(HOME),
            python=sys.version,
            version=ver,
            mediapipe=mediapipe.__version__,
            opencv=cv2.__version__,
            ffmpeg=shutil.which("ffmpeg"),
            blender=os.getenv("BLENDER")
            or shutil.which("blender")
            or shutil.which("/Applications/Blender.app/Contents/MacOS/Blender"),
            backends=available_backends(),
            modes=[m["name"] for m in list_modes()],
            tagging=tagging_status(),
        )
    if cmd == "search":
        return list(search(args.query))
    if cmd == "compare":
        return compare(args.reference, args.result)
    if cmd == "import":
        feat = {
            k: v
            for k, v in vars(args).items()
            if v and k not in ("file", "cmd")
        }
        # Normalise CLI dest names
        if feat.pop("contacts_3d", None):
            feat["contacts_3d"] = True
        if feat.pop("ik", None):
            feat["ik_correct"] = True
        if feat.get("mode") == "fast":
            feat["fast"] = True
        return ingest(args.file, feat)
    path = get(args.id)
    report = validate(path)
    if cmd == "validate":
        return report
    if cmd == "tag":
        if args.send_six_frames_to_openrouter and args.local:
            raise ValueError("Nur eines von --local oder --send-six-frames-to-openrouter")
        remote = (
            True
            if args.send_six_frames_to_openrouter
            else False
            if args.local
            else None
        )
        return tag(path, remote)
    if cmd == "storypipe":
        return story(args.id, args.actor, args.line, args.value, args.channel)
    if args.out.exists():
        raise ValueError("Ziel existiert bereits")
    if cmd == "community":
        pack(args.id, args.out, args.license, args.credit)
    elif args.out.suffix == ".zip":
        pack(args.id, args.out)
    elif args.out.suffix == ".fbx":
        blender(path / "motion.glb", args.out)
    elif args.out.suffix in (".glb", ".bvh", ".json"):
        shutil.copyfile(path / ("motion" + args.out.suffix), args.out)
    else:
        raise ValueError("Ausgabe .json .glb .bvh .fbx .zip")
    return str(args.out)


def main():
    try:
        result = run()
        if result is not None:
            print(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as e:
        print(json.dumps({"error": str(e)}), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
