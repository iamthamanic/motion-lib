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
    serve_p = sub.add_parser("serve")
    serve_p.add_argument("--no-browser", action="store_true")
    serve_p.add_argument(
        "--port",
        type=int,
        default=None,
        help="TCP port (default: motionlib.STUDIO_PORT or MOTIONLIB_STUDIO_PORT)",
    )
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
    a.add_argument(
        "--all",
        action="store_true",
        help="Include all qualities (FAIL/PENDING/VALIDATED); default is --dev",
    )
    a.add_argument(
        "--dev",
        action="store_true",
        help="Development path: TECHNICALLY_VALIDATED only (default when no quality flag)",
    )
    a.add_argument(
        "--production",
        action="store_true",
        help="Series production path: PRODUCTION_READY only (empty until visual_approved)",
    )
    a.add_argument(
        "--series",
        action="store_true",
        help="Automated series/render path: SERIES_CANDIDATE (acceptance PASS, no visual_approved)",
    )
    a.add_argument("--min-duration", type=float, dest="min_duration_s")
    a.add_argument("--max-duration", type=float, dest="max_duration_s")
    a.add_argument("--min-intensity", type=float)
    a.add_argument("--max-intensity", type=float)
    a.add_argument("--region", action="append", dest="body_regions", default=[])
    a.add_argument("--has-hands", action="store_true", default=None)
    a.add_argument("--no-hands", action="store_true")
    a.add_argument("--finger-tracks", action="store_true", dest="has_finger_tracks")
    a.add_argument("--locomotion", action="store_true", default=None)
    a.add_argument("--in-place", action="store_true", dest="in_place")
    a.add_argument("--loopable", action="store_true", default=None)
    a.add_argument("--mirrorable", action="store_true", default=None)
    a.add_argument("--license")
    a.add_argument("--source")
    a.add_argument("--action-class", dest="action_class")
    a.add_argument("--quality", action="append", dest="quality_status", default=[])
    a.add_argument("--filter-json", type=Path, dest="filter_json")
    a.add_argument("--limit", type=int, default=0)
    stats_p = cat.add_parser("stats")
    stats_p.add_argument("--index", type=Path, default=Path("library/index.json"))
    fetch_p = cat.add_parser("fetch")
    fetch_p.add_argument("id")
    fetch_p.add_argument("--dest", type=Path, default=Path("library"))
    fetch_p.add_argument("--ref", default="main")
    fetch_p.add_argument("--repo", default="iamthamanic/motion-lib")
    fetch_p.add_argument(
        "--local-mirror",
        type=Path,
        help="Repo root for offline fetch tests (reads library/… from disk)",
    )
    fetch_p.add_argument("--no-skip-existing", action="store_true")
    a = cat.add_parser("show")
    a.add_argument("id")
    a.add_argument("--index", type=Path, default=Path("library/index.json"))
    starter = cat.add_parser("starter")
    st = starter.add_subparsers(dest="starter_cmd", required=True)
    st.add_parser("build").add_argument(
        "root", type=Path, nargs="?", default=Path("library")
    )
    a = st.add_parser("regression")
    a.add_argument("--library", type=Path, default=Path("library"))
    a.add_argument("--catalog", type=Path, default=Path("library/starter-catalog.json"))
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
    a = sub.add_parser("storypipe-shot")
    a.add_argument("id")
    a.add_argument("actor")
    a.add_argument("line")
    a.add_argument("mapping", type=Path)
    a.add_argument("--actor-instance", default="k")
    a.add_argument("--shot", default="S1")
    a.add_argument("--library", type=Path, default=Path("golden"))
    a.add_argument("--mirror", action="store_true")
    a.add_argument("--fps", type=int)
    a = sub.add_parser("storypipe-search")
    a.add_argument("query", nargs="?", default="")
    a.add_argument("--index", type=Path, default=Path("library/index.json"))
    a = sub.add_parser("anime-check")
    a.add_argument("file", type=Path)
    a = sub.add_parser("extract-clips")
    a.add_argument("file", type=Path)
    a.add_argument("--asf", type=Path)
    a = sub.add_parser("import-source")
    a.add_argument("source", choices=[
        "cmu", "100style", "quaternius", "accad", "kinemiq", "meshy", "mixamo", "all"
    ])
    a.add_argument("--cache", type=Path, default=Path("library/_inbox"))
    a.add_argument("--library", type=Path, default=Path("library"))
    a.add_argument("--max-files", type=int)
    a.add_argument("--workers", type=int, default=1)
    a.add_argument("--dry-run", action="store_true")
    a.add_argument("--semantic", action="store_true")
    a.add_argument("--no-resume", action="store_true")
    a.add_argument("--report", type=Path, default=Path("library/reports/import-latest.json"))
    a = sub.add_parser("dedup-scan")
    a.add_argument("root", type=Path, nargs="?", default=Path("library"))
    a = sub.add_parser("import-finalize")
    a.add_argument("--library", type=Path, default=Path("library"))
    a.add_argument("--report", type=Path, default=Path("library/reports/import-latest.json"))
    a.add_argument("--asset-id", action="append", dest="asset_ids", default=[])
    a = sub.add_parser("release-manifest")
    a.add_argument("--library", type=Path, default=Path("library"))
    a.add_argument("--finalize-report", type=Path, default=Path("library/reports/import-finalize-latest.json"))
    a.add_argument("--label", type=str, default="")
    rep = sub.add_parser("reprocess-feet")
    rep.add_argument("--library", type=Path, default=HOME / "library")
    rep.add_argument("--id")
    rep.add_argument("--dry-run", action="store_true")
    rep.add_argument("--limit", type=int)
    rep.add_argument("--report", type=Path)
    a = sub.add_parser("license-gate")
    a.add_argument("license")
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
        from .catalog import CatalogFilter, build_index, search_index, write_index

        if args.catalog_cmd == "build":
            return write_index(args.root)
        if args.catalog_cmd == "stats":
            from .catalog_quality import quality_status_counts, usage_tier_counts

            idx = json.loads(Path(args.index).read_text(encoding="utf8"))
            counts = quality_status_counts(idx)
            return {
                "schema": idx.get("schema"),
                "count": idx.get("count"),
                "quality_status": counts,
                "usage_tiers": usage_tier_counts(idx),
                "production_ready": counts.get("PRODUCTION_READY", 0),
                "series_candidate": counts.get("SERIES_CANDIDATE", 0),
                "technically_validated": counts.get("TECHNICALLY_VALIDATED", 0),
            }
        if args.catalog_cmd == "fetch":
            from .github_catalog import GitHubCatalogClient

            client = GitHubCatalogClient(
                repo=args.repo,
                ref=args.ref,
                local_root=args.local_mirror,
            )
            return client.fetch_asset(
                args.id,
                Path(args.dest) / "assets",
                skip_existing=not args.no_skip_existing,
            )
        if args.catalog_cmd == "starter":
            from .starter_catalog import run_starter_regression, write_starter_catalog

            if args.starter_cmd == "build":
                return write_starter_catalog(args.root)
            return run_starter_regression(args.catalog, library_root=args.library)
        idx = json.loads(Path(args.index).read_text(encoding="utf8"))
        if args.catalog_cmd == "search":
            flt_kwargs: dict = {}
            if getattr(args, "filter_json", None):
                flt_kwargs = json.loads(Path(args.filter_json).read_text(encoding="utf8"))
            else:
                for key in (
                    "min_duration_s",
                    "max_duration_s",
                    "min_intensity",
                    "max_intensity",
                    "body_regions",
                    "license",
                    "source",
                    "action_class",
                    "quality_status",
                ):
                    val = getattr(args, key, None)
                    if val:
                        flt_kwargs[key] = val
                if args.has_hands:
                    flt_kwargs["has_hands"] = True
                if args.no_hands:
                    flt_kwargs["has_hands"] = False
                if args.has_finger_tracks:
                    flt_kwargs["has_finger_tracks"] = True
                if args.locomotion:
                    flt_kwargs["locomotion"] = True
                if args.in_place:
                    flt_kwargs["in_place"] = True
                if args.loopable:
                    flt_kwargs["loopable"] = True
                if args.mirrorable:
                    flt_kwargs["mirrorable"] = True
            # Agent-usable default: TECHNICALLY_VALIDATED (--dev). Explicit
            # --production keeps the PRODUCTION_READY gate (often empty).
            # Python API search_index(..., production_only=True) is unchanged.
            use_all = getattr(args, "all", False)
            use_dev = getattr(args, "dev", False)
            use_series = getattr(args, "series", False)
            use_production = getattr(args, "production", False)
            has_quality = bool(flt_kwargs.get("quality_status"))
            production_only = False
            if use_production and not (use_all or use_dev or use_series or has_quality):
                production_only = True
            elif use_all:
                production_only = False
            elif use_dev or (
                not use_series and not use_production and not has_quality
            ):
                # Default CLI path and explicit --dev
                production_only = False
                flt_kwargs.setdefault("quality_status", [])
                if "TECHNICALLY_VALIDATED" not in flt_kwargs["quality_status"]:
                    flt_kwargs["quality_status"].append("TECHNICALLY_VALIDATED")
            if use_series:
                production_only = False
                flt_kwargs.setdefault("quality_status", [])
                if "SERIES_CANDIDATE" not in flt_kwargs["quality_status"]:
                    flt_kwargs["quality_status"].append("SERIES_CANDIDATE")
                flt_kwargs["series_candidate_only"] = True
            hits = search_index(
                idx,
                args.query,
                production_only=production_only,
                filters=CatalogFilter.from_dict(flt_kwargs) if flt_kwargs else None,
            )
            if getattr(args, "limit", 0) > 0:
                hits = hits[: args.limit]
            return hits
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
    if cmd == "extract-clips":
        from .importers import extract_file

        report = extract_file(args.file, companion_asf=args.asf)
        return {
            "path": str(report.path),
            "format": report.format,
            "clip_count": len(report.clips),
            "clips": [
                {
                    "name": c.name,
                    "fps": c.fps,
                    "frames": 0 if c.points is None else len(c.points),
                    "format": c.source_format,
                    "meta": c.meta,
                }
                for c in report.clips
            ],
            "warnings": report.warnings,
            "errors": report.errors,
        }
    def _slim_import_summary(summary: dict) -> dict:
        """Drop bulky per-file result payloads; keep counts for finalize + audit."""
        out = {"schema": summary.get("schema"), "sources": {}, "totals": summary.get("totals")}
        for name, block in (summary.get("sources") or {}).items():
            if not isinstance(block, dict):
                out["sources"][name] = block
                continue
            slim_block = {k: v for k, v in block.items() if k != "items"}
            slim_items = []
            for row in block.get("items") or []:
                if not isinstance(row, dict):
                    continue
                entry = {k: row[k] for k in ("status", "id", "sha256", "error") if k in row}
                res = row.get("result") or {}
                if isinstance(res, dict):
                    entry["clips_identified"] = res.get("clips_identified")
                    entry["processed_ids"] = [
                        p.get("id") for p in (res.get("processed") or []) if p.get("id")
                    ]
                    entry["duplicates_count"] = len(res.get("duplicates") or [])
                    entry["tech_failed_count"] = len(res.get("tech_failed") or [])
                slim_items.append(entry)
            slim_block["items"] = slim_items
            out["sources"][name] = slim_block
        return out

    if cmd == "import-source":
        from .batch_ingest import run_all, run_source, write_summary

        if args.source == "all":
            summary = run_all(
                cache_dir=args.cache,
                library_root=args.library,
                max_files=args.max_files,
                workers=args.workers,
                resume=not args.no_resume,
                semantic=args.semantic,
                dry_run=args.dry_run,
            )
        else:
            summary = {
                "schema": "motionlib.import_report/1",
                "sources": {
                    args.source: run_source(
                        args.source,
                        cache_dir=args.cache,
                        library_root=args.library,
                        max_files=args.max_files,
                        workers=args.workers,
                        resume=not args.no_resume,
                        semantic=args.semantic,
                        dry_run=args.dry_run,
                    )
                },
            }
        write_summary(_slim_import_summary(summary), args.report)
        summary["report_path"] = str(args.report)
        return summary
    if cmd == "dedup-scan":
        from .dedup import scan_library

        return scan_library(args.root)
    if cmd == "import-finalize":
        from .import_finalize import finalize_import_batch

        report_path = args.report if args.report.is_file() else None
        return finalize_import_batch(
            args.library,
            import_report=report_path,
            candidate_ids=args.asset_ids or None,
        )
    if cmd == "release-manifest":
        from .release_manifest import build_release_manifest, write_release_manifest

        fin = args.finalize_report if args.finalize_report.is_file() else None
        man = build_release_manifest(args.library, import_finalize_report=fin)
        path = write_release_manifest(args.library, man, label=args.label or None)
        man["written_path"] = str(path)
        return man
    if cmd == "reprocess-feet":
        from .reprocess_foot import reprocess_item, reprocess_library

        if args.id:
            return reprocess_item(
                args.library / args.id,
                dry_run=args.dry_run,
            )
        out = reprocess_library(args.library, dry_run=args.dry_run, limit=args.limit)
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf8")
            out = dict(out, report_path=str(args.report))
        return out
    if cmd == "license-gate":
        from .license_gate import classify, gate_for_publish, build_provenance

        p = build_provenance(
            source="cli", original_id="check", license=args.license
        )
        return {"classify": classify(args.license), "gate": gate_for_publish(p)}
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
    if cmd == "storypipe-search":
        from .storypipe_adapter import search_motions

        return search_motions(args.query, index_path=args.index)
    if cmd == "storypipe-shot":
        from .core import read
        from .storypipe_adapter import (
            apply_to_benchmark_plan,
            build_clip_event,
            build_clip_from_mapping,
            load_motion,
            motionlib_provenance,
        )

        library_root = args.library
        if library_root.name == "00000000000a" or (library_root / "manifest.json").is_file():
            library_root = library_root.parent
        loaded = load_motion(args.id, library_root=library_root)
        frag = build_clip_from_mapping(
            loaded,
            args.mapping,
            args.actor,
            args.line,
            mirror=args.mirror,
            time_adapt_fps=args.fps,
        )
        ev = build_clip_event(frag, actor_instance=args.actor_instance, line_id=args.line)
        base = read(Path("benchmarks/wp05/base_benchmark.plan.json"))
        return apply_to_benchmark_plan(
            base,
            ev,
            shot_id=args.shot,
            provenance=motionlib_provenance(loaded),
        )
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
        import os

        import uvicorn

        from . import STUDIO_HOST, STUDIO_PORT, __version__

        port = args.port
        if port is None and os.environ.get("MOTIONLIB_STUDIO_PORT", "").isdigit():
            port = int(os.environ["MOTIONLIB_STUDIO_PORT"])
        if port is None:
            port = STUDIO_PORT
        os.environ["MOTIONLIB_STUDIO_PORT"] = str(port)
        url = f"http://{STUDIO_HOST}:{port}"
        print(f"MotionLib Studio v{__version__} → {url}", flush=True)
        if not args.no_browser:
            threading.Timer(1, lambda: webbrowser.open(url)).start()
        return uvicorn.run(
            "motionlib.web:app",
            host=STUDIO_HOST,
            port=port,
            proxy_headers=False,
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

        from .ollama_cloud import status as ollama_cloud_status
        from .semantic import tagging_status
        from .sources import list_sources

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
            ollama_cloud=ollama_cloud_status(),
            library_sources=list_sources(),
            meshy_key_set=bool(os.environ.get("MESHY_API_KEY")),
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
