#!/usr/bin/env python3
"""Two-pass linear loudness mastering for an MP4 (Python stdlib + ffmpeg only).

Adapted from cinecode (MIT, (c) 2026 Sarp Yıldız) scripts/master_audio.py.
The video stream is copied without re-encoding; only the audio is encoded again
(AAC 320 kbit/s, 48 kHz). Pass 1 measures, pass 2 applies one fixed gain with
``linear=true``, so the mix's dynamics stay intact. AAC lifts the true peak by
about 0.5-0.7 dB, so the filter aims at -2 dBTP and the delivered file is
checked against -1 dBTP.

Usage:
  python3 tools/master-audio.py in.mp4 --target -16 [--out out.mp4]

Default target is -16 LUFS (templates and QA checklist D5); -14 is the explicit
choice for social/YouTube delivery. Output defaults to ``<name>-master.mp4``
next to the input.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

AAC_TP = -2.0     # the encoder lifts the true peak; aim lower than the check
CHECK_TP = -1.0   # dBTP accepted in the delivered file


def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode != 0:
        sys.exit("ffmpeg failed:\n%s" % p.stderr[-3000:])
    return p.stderr


def last_json(text):
    blocks = re.findall(r"\{[^{}]*\}", text, re.S)
    if not blocks:
        sys.exit("could not find loudnorm JSON in ffmpeg output")
    return json.loads(blocks[-1])


def has_audio(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0",
                        "-show_entries", "stream=index", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    return bool(p.stdout.strip())


def ebur128(path):
    err = run(["ffmpeg", "-hide_banner", "-nostdin", "-i", path, "-vn",
               "-filter_complex", "ebur128=peak=true", "-f", "null", "-"])
    summary = err[err.rfind("Summary:"):]
    get = lambda key: re.search(rf"{key}:\s+(-?[\d.]+|-inf)", summary)

    def value(key):
        m = get(key)
        return m.group(1) if m else "?"

    return {"I": value("I"), "LRA": value("LRA"), "Peak": value("Peak")}


def measure(path, target, lra, pre=""):
    target_filter = "I=%s:TP=%s:LRA=%s" % (target, AAC_TP, lra)
    return last_json(run(["ffmpeg", "-hide_banner", "-nostdin", "-i", path, "-vn",
                          "-af", "%sloudnorm=%s:print_format=json" % (pre, target_filter),
                          "-f", "null", "-"]))


def _alimiter_latency_supported():
    """alimiter's latency option exists from FFmpeg 5.1; older builds reject it."""
    try:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-h", "filter=alimiter"],
                             capture_output=True, text=True).stdout
    except OSError:
        return False
    return "latency" in out


LIMITER_LATENCY = ":latency=1" if _alimiter_latency_supported() else ""


def limited(gain, ceiling, path, target, lra):
    """Apply the linear gain through a lookahead limiter, then measure again."""
    for _ in range(4):
        pre = ("volume=%.2fdB,alimiter=limit=%.4f:attack=5:release=60:level=0%s,"
               % (gain, 10 ** (ceiling / 20), LIMITER_LATENCY))
        m = measure(path, target, lra, pre)
        print("limit: +%.2f dB then a lookahead limiter at %.1f dBFS -> I=%s LUFS  TP=%s dBTP  LRA=%s LU"
              % (gain, ceiling, m["input_i"], m["input_tp"], m["input_lra"]))
        over = float(m["input_tp"]) + (target - float(m["input_i"])) - (AAC_TP - 0.3)
        if over <= 0:
            break
        ceiling -= over + 0.3
        gain += over + 0.3
    return pre, m, gain, ceiling


def master(source, output, target, lra):
    if not has_audio(source):
        sys.exit("%s has no audio stream; nothing to master" % source)
    m = measure(source, target, lra)
    print("pass 1: I=%s LUFS  TP=%s dBTP  LRA=%s LU  thresh=%s"
          % (m["input_i"], m["input_tp"], m["input_lra"], m["input_thresh"]))
    try:
        silent = float(m["input_i"]) <= -70
    except ValueError:
        silent = True
    if silent:
        cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-i", source, "-map", "0:v:0", "-map", "0:a:0",
               "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-movflags", "+faststart",
               "-shortest", output]
        subprocess.run(cmd, check=True)
        print("SILENT SOUNDTRACK (below -70 LUFS): copied without normalization")
        print("OK")
        return 0

    gain = target - float(m["input_i"])
    ceiling = AAC_TP - 1.5
    pre = ""
    if float(m["input_tp"]) + gain > AAC_TP - 0.5:
        pre, m, gain, ceiling = limited(gain, ceiling, source, target, lra)

    def encode(pre, m):
        af = ("%sloudnorm=I=%s:TP=%s:LRA=%s:measured_I=%s:measured_TP=%s:measured_LRA=%s:"
              "measured_thresh=%s:offset=%s:linear=true:print_format=json,apad"
              % (pre, target, AAC_TP, lra, m["input_i"], m["input_tp"], m["input_lra"],
                 m["input_thresh"], m["target_offset"]))
        cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-i", source,
               "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy", "-af", af,
               "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-movflags", "+faststart",
               "-shortest", output]
        out = run(cmd)
        return last_json(out)

    for attempt in range(4):
        r = encode(pre, m)
        mode = r.get("normalization_type", "?")
        print("pass 2: normalization_type=%s  output I=%s  TP=%s  LRA=%s"
              % (mode, r["output_i"], r["output_tp"], r["output_lra"]))
        if mode != "linear":
            print("WARNING: dynamic mode ran; the mix was compressed. Lower the peaks or raise --lra.")
        v = ebur128(output)
        print("re-measured from %s: I=%s LUFS  LRA=%s LU  true peak=%s dBFS"
              % (output, v["I"], v["LRA"], v["Peak"]))
        try:
            loud_ok, peak = abs(float(v["I"]) - target) <= 1.0, float(v["Peak"])
        except ValueError:
            break
        if loud_ok and peak <= CHECK_TP:
            print("OK")
            return 0
        if attempt == 3:
            break
        over = peak - CHECK_TP + 0.3
        print("the encoded peak is %.1f dB over: the limiter goes %.1f dB lower and it is encoded again"
              % (over - 0.3, over))
        pre, m, gain, ceiling = limited(gain + over, ceiling - over, source, target, lra)
    print("FAIL: outside target (I +/- 1 LU, true peak <= %.1f dBTP). Lower the mix peaks and run again."
          % CHECK_TP)
    return 1


def main():
    ap = argparse.ArgumentParser(
        description="Two-pass linear loudness mastering for an MP4 (video is copied).",
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("input", help="MP4 with the mixed audio")
    ap.add_argument("--target", type=float, default=-16.0,
                    help="integrated loudness target in LUFS (default -16; use -14 for social/YouTube)")
    ap.add_argument("--out", help="output MP4 (default: <input>-master.mp4)")
    ap.add_argument("--lra", type=float, default=20.0, help="loudness range target (default 20)")
    a = ap.parse_args()

    source = os.path.abspath(a.input)
    if not os.path.isfile(source):
        sys.exit("no such file: %s" % a.input)
    if not source.lower().endswith(".mp4"):
        sys.exit("input must be an MP4 (the video stream is copied without re-encoding)")
    output = os.path.abspath(a.out) if a.out else os.path.join(
        os.path.dirname(source), os.path.splitext(os.path.basename(source))[0] + "-master.mp4")
    if output == source:
        sys.exit("refusing to overwrite the input; choose another --out")
    print("input: %s  target: %s LUFS  output: %s" % (source, a.target, output))
    return master(source, output, a.target, a.lra)


if __name__ == "__main__":
    sys.exit(main())
