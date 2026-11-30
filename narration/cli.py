"""CLI for the narration mode layer (read-only).

Usage:
  python3 narration/cli.py mode   <project_dir>
  python3 narration/cli.py status <project_dir>
  python3 narration/cli.py plan   <project_dir> [--json]

Social-short narration source (narration/source.py, narration/elevenlabs_tts.py):
  python3 narration/cli.py source        <project_dir>                       # read-only
  python3 narration/cli.py set-source    <project_dir> my_voice|elevenlabs|none [--file F] [--voice V]
  python3 narration/cli.py process-voice <project_dir>                       # my_voice: clean the recording
  python3 narration/cli.py transcribe    <project_dir> [--model large-v3]    # local word timings
  python3 narration/cli.py tts-plan      <project_dir> --takes N             # cost gate entry, no call
  python3 narration/cli.py tts-generate  <project_dir>                       # only after human approval

mode/status/plan/source never render, never call a provider, never write to a project.
set-source writes meta.json; process-voice and transcribe write under assets/audio/voice/;
tts-plan writes only costgate/state; tts-generate is the one paid call, gated.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from narration import mode as mode_mod  # noqa: E402
from narration import plan as plan_mod  # noqa: E402


def cmd_mode(args) -> int:
    print(mode_mod.load(args.project))
    return 0


def cmd_status(args) -> int:
    doc = plan_mod.plan(args.project)
    print(plan_mod.render_report_md(doc))
    return 0


def cmd_plan(args) -> int:
    doc = plan_mod.plan(args.project)
    if args.json:
        print(json.dumps(doc, ensure_ascii=False, indent=2))
    else:
        print(plan_mod.render_report_md(doc))
    return 2 if args.require_unblocked and doc["blocked"] else 0


def _meta(project: str) -> dict:
    with open(os.path.join(project, "meta.json"), encoding="utf-8") as fh:
        return json.load(fh)


def cmd_source(args) -> int:
    from narration import source
    meta = _meta(args.project)
    mode, cfg, problems = source.resolve(meta)
    print(json.dumps({"mode": mode, "config": cfg, "problems": problems,
                      "findings": source.check(args.project, meta) if mode else []}, ensure_ascii=False, indent=2))
    return 0


def cmd_set_source(args) -> int:
    path = os.path.join(args.project, "meta.json")
    meta = _meta(args.project)
    ns = meta.get("narration_source") if isinstance(meta.get("narration_source"), dict) else {}
    ns["mode"] = args.mode
    if args.file:
        ns.setdefault("my_voice", {})["file"] = args.file
    if args.voice:
        ns.setdefault("elevenlabs", {})["voice"] = args.voice
    meta["narration_source"] = ns
    meta["narration"] = "off" if args.mode == "none" else "required"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("narration_source: %s (narration %s)" % (args.mode, meta["narration"]))
    return 0


def cmd_process_voice(args) -> int:
    from narration import source
    try:
        rec = source.process_recording(args.project, _meta(args.project))
    except source.SourceError as exc:
        print("ERROR: %s" % exc)
        return 1
    print(json.dumps({k: rec[k] for k in ("source", "output", "source_facts", "output_facts")},
                     ensure_ascii=False, indent=2))
    return 0


def cmd_transcribe(args) -> int:
    from narration import source
    mode, _cfg, _p = source.resolve(_meta(args.project))
    if mode != "my_voice":
        print("ERROR: transcribe times a my_voice recording; ElevenLabs takes carry provider timings")
        return 1
    try:
        doc = source.transcribe(args.project, source.PROCESSED, model=args.model)
    except source.SourceError as exc:
        print("ERROR: %s" % exc)
        return 1
    print("%d words -> %s" % (len(doc["words"]), source.TIMINGS))
    return 0


def cmd_tts_plan(args) -> int:
    from narration import elevenlabs_tts as el
    from costgate import gate as cost_gate
    meta = _meta(args.project)
    try:
        g = el.plan_gate(args.project, meta, args.takes)
    except el.TTSError as exc:
        print("ERROR: %s" % exc)
        return 1
    meta.setdefault("narration_source", {}).setdefault("elevenlabs", {})["cost_gate"] = g["gate_id"]
    with open(os.path.join(args.project, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(cost_gate.render_report_md(g))
    print("Generation is BLOCKED until a human runs: python3 costgate/cli.py approve %s --limit <usd>"
          % args.project)
    return 0


def cmd_tts_generate(args) -> int:
    from narration import elevenlabs_tts as el
    try:
        res = el.generate(args.project)
    except el.TTSError as exc:
        print("ERROR: %s" % exc)
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="narration", description="Narration mode (read-only)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("mode", help="print the project narration mode")
    p.add_argument("project")
    p.set_defaults(func=cmd_mode)

    p = sub.add_parser("status", help="print narration pipeline status")
    p.add_argument("project")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("plan", help="print the narration pipeline plan")
    p.add_argument("project")
    p.add_argument("--json", action="store_true")
    p.add_argument("--require-unblocked", action="store_true",
                   help="exit non-zero when a step is blocked")
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("source", help="social-short: narration source, read-only")
    p.add_argument("project")
    p.set_defaults(func=cmd_source)
    p = sub.add_parser("set-source", help="social-short: select my_voice | elevenlabs | none")
    p.add_argument("project")
    p.add_argument("mode", choices=("my_voice", "elevenlabs", "none"))
    p.add_argument("--file", help="my_voice: recording path inside the project")
    p.add_argument("--voice", help="elevenlabs: voice name (default Adeeb)")
    p.set_defaults(func=cmd_set_source)
    p = sub.add_parser("process-voice", help="my_voice: validate and clean the recording")
    p.add_argument("project")
    p.set_defaults(func=cmd_process_voice)
    p = sub.add_parser("transcribe", help="my_voice: local word timings for captions")
    p.add_argument("project")
    p.add_argument("--model", default="large-v3")
    p.set_defaults(func=cmd_transcribe)
    p = sub.add_parser("tts-plan", help="elevenlabs: cost gate entry for N takes (no call)")
    p.add_argument("project")
    p.add_argument("--takes", type=int, required=True)
    p.set_defaults(func=cmd_tts_plan)
    p = sub.add_parser("tts-generate", help="elevenlabs: generate or reuse the take (needs approval)")
    p.add_argument("project")
    p.set_defaults(func=cmd_tts_generate)
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
