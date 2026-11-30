"""Narration source (social-short): my_voice | elevenlabs | none.

No network, no Keychain, no writes outside temp dirs (the cost gate is stubbed).
Audio tests need ffmpeg and skip without it.

Run:  python3 -m unittest discover -s narration/tests -p test_source.py -v
"""

from __future__ import annotations

import base64
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _ROOT)

from narration import cli as ncli, elevenlabs_tts as el, source  # noqa: E402
from review import process  # noqa: E402
from timing import adapter  # noqa: E402

FFMPEG = shutil.which("ffmpeg") is not None
SECRET = "sk-test-SECRET-0123456789"
SCRIPT = "# script\n\n## Narration\nعندك عشر مشاكل في مشروعك. أي وحدة تحل أول؟\n"


def make(tmp, mode="my_voice", recording=None, audio_src=None, duration=25):
    p = os.path.join(tmp, "p")
    os.makedirs(os.path.join(p, "assets", "audio", "voice", "source"))
    meta = {"profile": "social-short", "narration": "off" if mode == "none" else "required",
            "narration_source": {"mode": mode, "my_voice": {"file": recording},
                                 "elevenlabs": {"voice": "Adeeb", "model": "eleven_v3", "takes": []}}}
    with open(os.path.join(p, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh)
    audio = '<audio id="narration" src="%s" data-start="0"></audio>' % audio_src if audio_src else ""
    with open(os.path.join(p, "index.html"), "w", encoding="utf-8") as fh:
        fh.write('<div data-composition-id="main" data-duration="%s">%s</div>' % (duration, audio))
    with open(os.path.join(p, "script.md"), "w", encoding="utf-8") as fh:
        fh.write(SCRIPT)
    return p, meta


def tone(path, seconds=3.0, volume=0.05):
    """A speech-band test signal with noise (stands in for a recording)."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "sine=frequency=220:duration=%s:sample_rate=44100" % seconds, "-f", "lavfi", "-i",
                    "anoisesrc=d=%s:c=pink:a=0.01:r=44100" % seconds, "-filter_complex",
                    "[0:a]volume=%s[a];[a][1:a]amix=inputs=2:normalize=0" % volume, path], check=True)


def codes(findings, sev="ERROR"):
    return sorted(f["code"] for f in findings if f["severity"] == sev)


class ResolveTests(unittest.TestCase):
    def test_modes_and_consistency(self):
        self.assertEqual(source.resolve({"narration": "required", "narration_source": {"mode": "my_voice"}})[2], [])
        self.assertEqual(source.resolve({"narration": "off", "narration_source": "none"})[0], "none")
        self.assertTrue(source.resolve({"narration": "off", "narration_source": {"mode": "my_voice"}})[2])
        self.assertTrue(source.resolve({"narration": "required", "narration_source": {"mode": "none"}})[2])
        self.assertIsNone(source.resolve({"narration_source": {"mode": "robot"}})[0])
        self.assertIsNone(source.resolve({})[0])

    def test_set_source_keeps_narration_consistent(self):
        with tempfile.TemporaryDirectory() as tmp:
            p, _m = make(tmp)
            for mode, narration in (("none", "off"), ("elevenlabs", "required"), ("my_voice", "required")):
                ncli.main(["set-source", p, mode, "--file", "assets/audio/voice/source/me.m4a"])
                with open(os.path.join(p, "meta.json"), encoding="utf-8") as fh:
                    meta = json.load(fh)
                self.assertEqual((meta["narration_source"]["mode"], meta["narration"]), (mode, narration))
                self.assertEqual(source.resolve(meta)[2], [])


class MyVoiceTests(unittest.TestCase):
    def test_missing_recording_blocks_and_never_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            p, meta = make(tmp)
            out = source.check(p, meta, 25)
        self.assertEqual(codes(out), ["narration_recording_missing"])
        self.assertIn("no fallback to ElevenLabs", out[0]["detail"])

    def test_unsupported_format(self):
        info, problems = source.probe_recording("/tmp/voice.ogg")
        self.assertIsNone(info)
        self.assertIn("recording must be", problems[0])

    @unittest.skipUnless(FFMPEG, "ffmpeg not installed")
    def test_process_keeps_duration_and_normalizes(self):
        with tempfile.TemporaryDirectory() as tmp:
            rel = "assets/audio/voice/source/me.wav"
            p, meta = make(tmp, recording=rel, audio_src=source.PROCESSED)
            tone(os.path.join(p, rel))
            self.assertEqual(codes(source.check(p, meta, 25)), ["narration_not_processed"])
            rec = source.process_recording(p, meta)
            out = os.path.join(p, source.PROCESSED)
            self.assertAlmostEqual(rec["output_facts"]["duration_s"], rec["source_facts"]["duration_s"], delta=0.05)
            self.assertEqual((rec["output_facts"]["sample_rate"], rec["output_facts"]["channels"]), (48000, 1))
            loud = process.loudness(out)
            self.assertAlmostEqual(loud["integrated_lufs"], source.TARGET_LUFS, delta=1.5)
            self.assertLessEqual(loud["true_peak_dbtp"], -0.9)
            self.assertEqual(rec["source_sha256"], source.sha256(os.path.join(p, rel)))
            found = source.check(p, meta, 25)
            self.assertEqual(codes(found), [])
            self.assertEqual(codes(found, "WARNING"), ["narration_timing_missing"])
            with open(out, "ab") as fh:                       # edited after processing
                fh.write(b"\0\0")
            self.assertIn("narration_processed_modified", codes(source.check(p, meta, 25)))
            tone(os.path.join(p, rel), seconds=4.0)           # a new recording
            self.assertIn("narration_not_processed", codes(source.check(p, meta, 25)))

    @unittest.skipUnless(FFMPEG, "ffmpeg not installed")
    def test_relative_project_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            rel = "assets/audio/voice/source/me.wav"
            p, meta = make(tmp, recording=rel)
            tone(os.path.join(p, rel))
            cwd = os.getcwd()
            os.chdir(tmp)
            try:
                rec = source.process_recording("p", meta)
            finally:
                os.chdir(cwd)
            self.assertTrue(os.path.isfile(os.path.join(p, source.PROCESSED)))
            self.assertEqual(rec["output"], source.PROCESSED)

    @unittest.skipUnless(FFMPEG, "ffmpeg not installed")
    def test_narration_longer_than_video_and_missing_audio_element(self):
        with tempfile.TemporaryDirectory() as tmp:
            rel = "assets/audio/voice/source/me.wav"
            p, meta = make(tmp, recording=rel, duration=2)
            tone(os.path.join(p, rel), seconds=3.0)
            source.process_recording(p, meta)
            self.assertEqual(codes(source.check(p, meta, 2.0)),
                             ["narration_longer_than_video", "narration_not_in_composition"])

    @unittest.skipUnless(FFMPEG, "ffmpeg not installed")
    def test_silent_or_short_recording_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "s.wav")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                            "anullsrc=r=44100:cl=mono", "-t", "0.5", path], check=True)
            _info, problems = source.probe_recording(path)
            self.assertTrue(any("minimum" in x for x in problems))

    def test_transcribe_writes_canonical_timings(self):
        words = [{"text": "عندك", "start": 0.1, "end": 0.5, "id": "w0"},
                 {"text": "عشر", "start": 0.5, "end": 0.9, "id": "w1"}]

        def runner(argv, cwd, **kw):
            self.assertNotIn("elevenlabs", " ".join(argv))
            with open(os.path.join(cwd, "transcript.json"), "w", encoding="utf-8") as fh:
                json.dump(words, fh)
            return subprocess.CompletedProcess(argv, 0, "", "")

        with tempfile.TemporaryDirectory() as tmp:
            p, _m = make(tmp)
            with open(os.path.join(p, source.PROCESSED), "wb") as fh:
                fh.write(b"RIFF")
            doc = source.transcribe(p, source.PROCESSED, runner=runner)
            self.assertEqual(doc["provider"], "whisper-local")
            self.assertEqual([w["word"] for w in doc["words"]], ["عندك", "عشر"])
            self.assertTrue(os.path.isfile(os.path.join(p, source.TIMINGS)))

    def test_script_similarity(self):
        words = [{"word": w} for w in "عندك عشر مشاكل في مشروعك اي وحده تحل اول".split()]
        self.assertGreater(source.script_similarity("عندك عشر مشاكل في مشروعك. أي وحدة تحل أول؟", words), 0.95)
        self.assertLess(source.script_similarity("كلام مختلف تماما هنا", words), source.SCRIPT_MISMATCH)


class NoneModeTests(unittest.TestCase):
    def test_none_rejects_a_narration_track(self):
        with tempfile.TemporaryDirectory() as tmp:
            p, meta = make(tmp, mode="none", audio_src="assets/audio/voice/x.wav")
            self.assertEqual(codes(source.check(p, meta)), ["narration_unexpected"])
            p2, meta2 = make(os.path.join(tmp, "b"), mode="none")
            self.assertEqual(source.check(p2, meta2), [])


def tts_response():
    text = "أي وحدة"
    chars = list(text)
    starts = [i * 0.1 for i in range(len(chars))]
    return {"audio_base64": base64.b64encode(b"ID3fake-mp3").decode(),
            "alignment": {"characters": chars, "character_start_times_seconds": starts,
                          "character_end_times_seconds": [s + 0.1 for s in starts]}}


class FakeOpener:
    def __init__(self, fail=None):
        self.calls, self.fail = [], fail

    def __call__(self, req, timeout=None):
        self.calls.append((req.get_method(), req.full_url, req.get_header("Xi-api-key")))
        if self.fail:
            raise urllib.error.HTTPError(req.full_url, self.fail, "err", {}, io.BytesIO(b"{}"))
        body = {"voices": [{"name": "Adeeb - Neutral and Natural", "voice_id": "v-adeeb"}]} \
            if req.full_url.endswith("/voices") else tts_response()
        return io.BytesIO(json.dumps(body).encode())


class ElevenLabsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p, self.meta = make(self.tmp.name, mode="elevenlabs")
        self.meta["narration_source"]["elevenlabs"]["cost_gate"] = "g1"
        with open(os.path.join(self.p, "meta.json"), "w", encoding="utf-8") as fh:
            json.dump(self.meta, fh)
        self.gate = None
        self._load = el.cost_gate.load_gate
        el.cost_gate.load_gate = lambda gid: self.gate
        self.key_reads = 0

    def tearDown(self):
        el.cost_gate.load_gate = self._load
        self.tmp.cleanup()

    def key(self):
        self.key_reads += 1
        return SECRET

    def approve(self, takes):
        self.gate = {"status": "approved", "items": [{"asset_type": "tts", "requests": takes}]}

    def test_no_generation_without_approved_gate(self):
        opener = FakeOpener()
        for gate in (None, {"status": "awaiting_approval", "items": [{"asset_type": "tts", "requests": 3}]}):
            self.gate = gate
            with self.assertRaises(el.TTSError):
                el.generate(self.p, key_reader=self.key, opener=opener)
        self.assertEqual((self.key_reads, opener.calls), (0, []))
        self.assertEqual(codes(source.check(self.p, self.meta)), ["narration_tts_missing"])

    def test_generate_then_reuse_then_take_limit(self):
        self.approve(1)
        opener = FakeOpener()
        res = el.generate(self.p, key_reader=self.key, opener=opener)
        self.assertEqual((res["status"], res["paid_call"]), ("generated", True))
        self.assertEqual([c[0] for c in opener.calls], ["GET", "POST"])
        self.assertIn("/text-to-speech/v-adeeb/with-timestamps", opener.calls[1][1])
        again = FakeOpener()
        self.assertEqual(el.generate(self.p, key_reader=self.key, opener=again)["status"], "reused")
        self.assertEqual(again.calls, [])
        with open(os.path.join(self.p, "script.md"), "a", encoding="utf-8") as fh:
            fh.write("جملة جديدة\n")
        with self.assertRaises(el.TTSError) as ctx:                    # 1 approved take already used
            el.generate(self.p, key_reader=self.key, opener=FakeOpener())
        self.assertIn("approved take", str(ctx.exception))

    def test_key_never_leaves_memory(self):
        self.approve(2)
        el.generate(self.p, key_reader=self.key, opener=FakeOpener())
        for base, _d, names in os.walk(self.p):
            for n in names:
                with open(os.path.join(base, n), "rb") as fh:
                    self.assertNotIn(SECRET.encode(), fh.read(), n)
        with self.assertRaises(el.TTSError) as ctx:
            with open(os.path.join(self.p, "script.md"), "a", encoding="utf-8") as fh:
                fh.write("تغيير\n")
            el.generate(self.p, key_reader=self.key, opener=FakeOpener(fail=401))
        self.assertNotIn(SECRET, str(ctx.exception))
        self.assertIn("HTTP 401", str(ctx.exception))

    def test_only_when_selected(self):
        self.approve(3)
        for mode in ("my_voice", "none"):
            ncli.main(["set-source", self.p, mode])
            with self.assertRaises(el.TTSError):
                el.generate(self.p, key_reader=self.key, opener=FakeOpener())
        self.assertEqual(self.key_reads, 0)

    def test_keychain_reader(self):
        ok = lambda *a, **k: subprocess.CompletedProcess(a, 0, SECRET + "\n", "")   # noqa: E731
        self.assertEqual(el.read_key(runner=ok), SECRET)
        missing = lambda *a, **k: subprocess.CompletedProcess(a, 44, "", "not found")   # noqa: E731
        with self.assertRaises(el.TTSError) as ctx:
            el.read_key(runner=missing)
        self.assertIn("security add-generic-password", str(ctx.exception))

    def test_plan_gate_counts_takes(self):
        saved = []
        orig = el.cost_gate.save_gate
        el.cost_gate.save_gate = lambda g: saved.append(g)
        try:
            g = el.plan_gate(self.p, self.meta, 3, now="2026-10-16T12:00:00+03:00")
        finally:
            el.cost_gate.save_gate = orig
        item = g["items"][0]
        self.assertEqual((item["provider"], item["model"], item["requests"]), ("ElevenLabs", "eleven_v3", 3))
        self.assertEqual(item["quantity"], len(source.script_text(self.p)) * 3)
        self.assertEqual(g["status"], "awaiting_approval")
        self.assertEqual(el.approved_takes(g), 0)
        self.assertEqual(el.approved_takes(dict(g, status="approved")), 3)


class WhisperAdapterTests(unittest.TestCase):
    def test_list_and_dict_shapes(self):
        words = [{"text": "أ", "start": 0.0, "end": 0.2}, {"text": "ب", "start": 0.2, "end": 0.5}]
        for shape in (words, {"words": words}):
            doc = adapter.normalize("whisper", shape, audio_duration_ms=1000)
            self.assertEqual((doc["provider"], len(doc["words"])), ("whisper-local", 2))


if __name__ == "__main__":
    unittest.main()
