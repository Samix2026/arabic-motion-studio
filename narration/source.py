"""Narration source for social-short projects: my_voice | elevenlabs | none.

Stored in meta.json:

    "narration": "required" | "off",              # existing mode (narration/mode.py)
    "narration_source": {
      "mode": "my_voice" | "elevenlabs" | "none",
      "my_voice":   {"file": "assets/audio/voice/source/<recording>.wav|mp3|m4a"},
      "elevenlabs": {"voice": "Adeeb", "voice_id": null, "model": "eleven_v3",
                     "approved_takes": 0, "cost_gate": null, "takes": []}
    }

- my_voice: the user's own recording. It is validated, then cleaned once (high-pass,
  light noise reduction, gentle EQ, two-pass loudness normalization, peak limiting)
  into assets/audio/voice/narration.wav. The words are never edited, cut or replaced;
  the output must keep the source duration. Word timings come from local
  transcription (HyperFrames transcribe) and are used only for captions.
- elevenlabs: narration/elevenlabs_tts.py, behind the cost gate.
- none: no narration; captions and sound effects only.

There is no fallback between modes: a missing recording never turns into TTS.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from review import process

MODES = ("my_voice", "elevenlabs", "none")
DEFAULT_MODE = "my_voice"
RECORDING_EXT = (".wav", ".mp3", ".m4a")
PROCESSED = "assets/audio/voice/narration.wav"
SIDECAR = "assets/audio/voice/narration.processing.json"
TIMINGS = "assets/audio/voice/narration.word-timings.json"
MIN_SECONDS, MIN_SAMPLE_RATE, MIN_LUFS = 1.0, 16000, -50.0
TARGET_LUFS, TARGET_TP, TARGET_LRA = -16.0, -1.5, 11.0
# Speech clean-up: rumble high-pass, light FFT denoise, -2 dB low-mid, +1.5 dB presence.
CLEANUP = ("highpass=f=70,afftdn=nr=8:nf=-45,"
           "equalizer=f=250:t=q:w=1.0:g=-2,equalizer=f=4000:t=q:w=1.0:g=1.5")
LIMITER = "alimiter=limit=0.891:level=false"     # 0.891 ≈ -1 dBFS ceiling
SCRIPT_MISMATCH = 0.85                            # word-sequence similarity below this warns
ERROR, WARNING, INFO = "ERROR", "WARNING", "INFO"


class SourceError(ValueError):
    pass


def _f(sev: str, code: str, detail: str) -> Dict:
    return {"severity": sev, "code": code, "detail": detail}


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve(meta: Optional[Dict]) -> Tuple[Optional[str], Dict, List[str]]:
    """(mode, config, problems). The mode must agree with meta.json → narration."""
    meta = meta or {}
    ns = meta.get("narration_source")
    if ns is None:
        return None, {}, ["meta.json has no narration_source (my_voice | elevenlabs | none)"]
    if isinstance(ns, str):
        ns = {"mode": ns}
    if not isinstance(ns, dict) or ns.get("mode") not in MODES:
        return None, {}, ["narration_source.mode must be one of %s" % ", ".join(MODES)]
    mode, problems = ns["mode"], []
    narration = meta.get("narration", "off")
    narration = narration.get("mode") if isinstance(narration, dict) else narration
    want = "off" if mode == "none" else "required"
    if narration != want:
        problems.append("narration_source.mode %r needs meta.json → narration %r (found %r)"
                        % (mode, want, narration))
    return mode, ns, problems


# ---------------------------------------------------------------- my_voice

def probe_recording(path: str) -> Tuple[Optional[Dict], List[str]]:
    """Facts about a user recording, or the problems that make it unusable."""
    if os.path.splitext(path)[1].lower() not in RECORDING_EXT:
        return None, ["recording must be %s" % " / ".join(RECORDING_EXT)]
    if not os.path.isfile(path):
        return None, ["recording not found: %s" % path]
    try:
        probe = process.probe_media(path)
    except process.ProcessError as exc:
        return None, ["recording could not be read: %s" % exc]
    a = next((s for s in probe.get("streams", []) if s.get("codec_type") == "audio"), None)
    if a is None:
        return None, ["recording has no audio stream"]
    info = {"codec": a.get("codec_name"), "sample_rate": int(a.get("sample_rate") or 0),
            "channels": a.get("channels"),
            "duration_s": round(float(a.get("duration") or probe.get("format", {}).get("duration") or 0), 3)}
    problems = []
    if info["duration_s"] < MIN_SECONDS:
        problems.append("recording is %.2fs; minimum %.1fs" % (info["duration_s"], MIN_SECONDS))
    if info["sample_rate"] < MIN_SAMPLE_RATE:
        problems.append("sample rate %d Hz is below %d Hz" % (info["sample_rate"], MIN_SAMPLE_RATE))
    try:
        loud = process.loudness(path)
        info["integrated_lufs"] = loud.get("integrated_lufs")
        if loud.get("integrated_lufs") is not None and loud["integrated_lufs"] < MIN_LUFS:
            problems.append("recording is near-silent (%s LUFS)" % loud["integrated_lufs"])
    except process.ProcessError as exc:
        problems.append("loudness could not be measured: %s" % exc)
    return info, problems


def _ffmpeg(args: List[str], cwd: str) -> Tuple[int, str]:
    rc, _out, err = process._run_bounded([process.which_ffmpeg(), "-hide_banner", "-nostdin"] + args,
                                         timeout=600, cwd=cwd, max_stdout=1 << 20, max_stderr=4 << 20)
    return rc, err.decode("utf-8", "replace")


def process_recording(project: str, meta: Dict) -> Dict:
    """Clean the user's recording into PROCESSED (+ SIDECAR). Never changes the words."""
    mode, cfg, problems = resolve(meta)
    if mode != "my_voice":
        raise SourceError("narration_source.mode is %r, not my_voice" % mode)
    rel = (cfg.get("my_voice") or {}).get("file")
    if not rel:
        raise SourceError("narration_source.my_voice.file is not set")
    project = os.path.abspath(project)        # ffmpeg runs with cwd=project
    src = os.path.join(project, rel)
    info, problems = probe_recording(src)
    if problems:
        raise SourceError("; ".join(problems))
    out = os.path.join(project, PROCESSED)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    measure = "%s,loudnorm=I=%s:TP=%s:LRA=%s:print_format=json" % (CLEANUP, TARGET_LUFS, TARGET_TP, TARGET_LRA)
    rc, err = _ffmpeg(["-i", src, "-af", measure, "-f", "null", "-"], project)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", err)
    if rc != 0 or not m:
        raise SourceError("loudness measurement failed: %s" % err[-300:])
    meas = json.loads(m.group(0))
    chain = ("%s,loudnorm=I=%s:TP=%s:LRA=%s:measured_I=%s:measured_TP=%s:measured_LRA=%s:"
             "measured_thresh=%s:offset=%s:linear=true,%s" % (
                 CLEANUP, TARGET_LUFS, TARGET_TP, TARGET_LRA, meas["input_i"], meas["input_tp"],
                 meas["input_lra"], meas["input_thresh"], meas["target_offset"], LIMITER))
    rc, err = _ffmpeg(["-y", "-i", src, "-af", chain, "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", out], project)
    if rc != 0:
        raise SourceError("processing failed: %s" % err[-300:])
    after, _p = probe_recording(out)
    if after is None or abs(after["duration_s"] - info["duration_s"]) > 0.05:
        raise SourceError("processed duration %s differs from the recording %s: nothing may be cut"
                          % (after and after["duration_s"], info["duration_s"]))
    record = {"source": rel, "source_sha256": sha256(src), "output": PROCESSED, "output_sha256": sha256(out),
              "processing": {"cleanup": CLEANUP, "loudness": {"I": TARGET_LUFS, "TP": TARGET_TP, "LRA": TARGET_LRA,
                                                              "linear": True, "measured": meas},
                             "limiter": LIMITER, "sample_rate": 48000, "channels": 1},
              "source_facts": info, "output_facts": after,
              "processed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with open(os.path.join(project, SIDECAR), "w", encoding="utf-8") as fh:
        json.dump(record, fh, ensure_ascii=False, indent=2)
    return record


def transcribe(project: str, audio_rel: str, model: str = "large-v3", runner=subprocess.run) -> Dict:
    """Word timings for a narration file by local transcription (no paid call).
    Writes TIMINGS in the canonical schema. The audio is not modified."""
    from timing import adapter
    project = os.path.abspath(project)
    audio = os.path.join(project, audio_rel)
    tmp = tempfile.mkdtemp(prefix="ms-transcribe-")
    try:
        shutil.copy(audio, os.path.join(tmp, os.path.basename(audio)))
        res = runner(["npx", "--yes", "hyperframes", "transcribe", os.path.basename(audio), "-d", tmp,
                      "-l", "ar", "-m", model, "--json"], cwd=tmp, capture_output=True, text=True, timeout=1800)
        path = os.path.join(tmp, "transcript.json")
        if res.returncode != 0 or not os.path.isfile(path):
            raise SourceError("transcription failed: %s" % (res.stderr or res.stdout)[-300:])
        with open(path, encoding="utf-8") as fh:
            words = json.load(fh)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    info, _problems = probe_recording(audio)
    doc = adapter.normalize("whisper", words,
                            audio_duration_ms=int(round(info["duration_s"] * 1000)) if info else None)
    out = os.path.join(project, TIMINGS)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2)
    return doc


# ---------------------------------------------------------------- script

_AR_DIACRITICS = re.compile(r"[ً-ْـ]")


def _tokens(text: str) -> List[str]:
    text = _AR_DIACRITICS.sub("", text)
    text = re.sub(r"[إأآ]", "ا", text).replace("ة", "ه").replace("ى", "ي")
    return re.findall(r"\w+", text.lower())          # \w covers Arabic letters, not ؟ or ،


def script_text(project: str) -> Optional[str]:
    """The narration text: script.md '## Narration' section (comments removed)."""
    try:
        with open(os.path.join(project, "script.md"), encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return None
    m = re.search(r"^##\s+Narration\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    if not m:
        return None
    body = re.sub(r"<!--.*?-->", "", m.group(1), flags=re.S).strip()
    return body or None


def script_similarity(script: str, words: List[Dict]) -> float:
    spoken = _tokens(" ".join(w.get("word", "") for w in words))
    return round(difflib.SequenceMatcher(None, _tokens(script), spoken).ratio(), 3)


# ---------------------------------------------------------------- build check

def _audio_srcs(project: str) -> Dict[str, str]:
    try:
        with open(os.path.join(project, "index.html"), encoding="utf-8") as fh:
            html = fh.read()
    except OSError:
        return {}
    out = {}
    for tag in re.findall(r"<audio\b[^>]*>", html):
        i, s = re.search(r'\bid="([^"]+)"', tag), re.search(r'\bsrc="([^"]+)"', tag)
        if i and s:
            out[i.group(1)] = os.path.normpath(s.group(1))
    return out


def check(project: str, meta: Dict, video_duration: Optional[float] = None) -> List[Dict]:
    """Narration-source findings for the build stage (social-short projects)."""
    mode, cfg, problems = resolve(meta)
    out = [_f(ERROR, "narration_source_invalid", p) for p in problems]
    if mode is None:
        return out
    audio = _audio_srcs(project)
    if mode == "none":
        if "narration" in audio:
            out.append(_f(ERROR, "narration_unexpected", "narration_source is none but index.html has "
                          "<audio id=\"narration\">"))
        return out
    if mode == "my_voice":
        rel = (cfg.get("my_voice") or {}).get("file")
        src = os.path.join(project, rel) if rel else None
        if not src or not os.path.isfile(src):
            return out + [_f(ERROR, "narration_recording_missing",
                             "my_voice needs the user's recording (narration_source.my_voice.file) before a "
                             "narrated render; there is no fallback to ElevenLabs")]
        _info, bad = probe_recording(src)
        out += [_f(ERROR, "narration_recording_invalid", p) for p in bad]
        side = os.path.join(project, SIDECAR)
        rec = None
        if os.path.isfile(side):
            with open(side, encoding="utf-8") as fh:
                rec = json.load(fh)
        processed = os.path.join(project, PROCESSED)
        if rec is None or not os.path.isfile(processed) or rec.get("source_sha256") != sha256(src):
            out.append(_f(ERROR, "narration_not_processed", "run `python3 narration/cli.py process-voice <project>` "
                          "for the current recording"))
        elif rec.get("output_sha256") != sha256(processed):
            out.append(_f(ERROR, "narration_processed_modified", "%s no longer matches its processing record"
                          % PROCESSED))
        expected = os.path.normpath(PROCESSED)
    else:
        from narration import elevenlabs_tts
        take = elevenlabs_tts.current_take(project, meta)
        if take is None:
            return out + [_f(ERROR, "narration_tts_missing",
                             "no ElevenLabs take for the current script and settings; generating one needs "
                             "explicit cost approval (narration/cli.py tts-plan, then tts-generate)")]
        expected = os.path.normpath(take["file"])
    narr = os.path.join(project, expected)
    if video_duration and os.path.isfile(narr):
        facts, _p = probe_recording(narr)
        if facts and facts["duration_s"] > video_duration + 0.05:
            out.append(_f(ERROR, "narration_longer_than_video",
                          "narration is %.2fs but the video is %.2fs; extend the scenes (never speed up or cut "
                          "the voice)" % (facts["duration_s"], video_duration)))
    if audio.get("narration") != expected:
        out.append(_f(ERROR, "narration_not_in_composition", "index.html needs <audio id=\"narration\" src=\"%s\">"
                      % expected))
    timings = os.path.join(project, TIMINGS) if mode == "my_voice" else \
        os.path.join(project, os.path.splitext(expected)[0] + ".word-timings.json")
    if not os.path.isfile(timings):
        out.append(_f(WARNING, "narration_timing_missing", "no word timings for caption sync (%s)"
                      % os.path.relpath(timings, project)))
    elif mode == "my_voice":
        script = script_text(project)
        with open(timings, encoding="utf-8") as fh:
            words = json.load(fh).get("words") or []
        if script and script_similarity(script, words) < SCRIPT_MISMATCH:
            out.append(_f(WARNING, "narration_script_mismatch",
                          "the recording differs from script.md § Narration (similarity %.2f); captions must "
                          "follow what was said; the recording is never edited" % script_similarity(script, words)))
    return out
