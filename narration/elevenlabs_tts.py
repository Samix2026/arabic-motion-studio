"""ElevenLabs narration for social-short projects (narration_source.mode = elevenlabs).

- Key: macOS Keychain only (service "elevenlabs", account "motion-studio"). It is read
  into memory for the request header and never printed, logged, cached or written.
  Store it yourself:  security add-generic-password -s elevenlabs -a motion-studio -w
- Cost: `plan_gate` builds a cost-gate entry (costgate/) for N takes. Nothing is
  generated until a human approves that gate (`python3 costgate/cli.py approve`).
  The number of allowed takes comes from the approved gate, not from meta.json.
- Reuse: a take is keyed by sha256(script text, voice, model, settings). An existing
  take for the current key is reused; no call is made.

Default voice: Adeeb (model eleven_v3), the Saudi voice of earlier Motion Studio work.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional

from costgate import gate as cost_gate
from narration import source

KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT = "elevenlabs", "motion-studio"
DEFAULT_VOICE, DEFAULT_MODEL = "Adeeb", "eleven_v3"
API = "https://api.elevenlabs.io/v1"
TAKES_DIR = "assets/audio/voice/elevenlabs"


class TTSError(RuntimeError):
    pass


def settings(meta: Dict) -> Dict:
    _mode, cfg, _p = source.resolve(meta)
    el = cfg.get("elevenlabs") or {}
    return {"voice": el.get("voice") or DEFAULT_VOICE, "voice_id": el.get("voice_id"),
            "model": el.get("model") or DEFAULT_MODEL, "voice_settings": el.get("voice_settings") or {},
            "cost_gate": el.get("cost_gate"), "takes": el.get("takes") or []}


def take_key(text: str, s: Dict) -> str:
    blob = json.dumps({"text": text, "voice": s["voice"], "voice_id": s["voice_id"], "model": s["model"],
                       "voice_settings": s["voice_settings"]}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def _take_paths(key: str) -> Dict[str, str]:
    base = os.path.join(TAKES_DIR, "narration-%s" % key)
    return {"file": base + ".mp3", "timings": base + ".word-timings.json", "record": base + ".json"}


def current_take(project: str, meta: Dict) -> Optional[Dict]:
    """The take for the current script and settings, if it was generated before."""
    text = source.script_text(project)
    if not text:
        return None
    key = take_key(text, settings(meta))
    paths = _take_paths(key)
    if os.path.isfile(os.path.join(project, paths["file"])):
        return dict(paths, key=key)
    return None


def plan_gate(project: str, meta: Dict, takes: int, now: Optional[str] = None) -> Dict:
    """Cost-gate entry for `takes` generations of the current script. No provider contact."""
    text = source.script_text(project)
    if not text:
        raise TTSError("script.md has no '## Narration' section")
    if not isinstance(takes, int) or takes < 1:
        raise TTSError("takes must be a positive integer")
    s = settings(meta)
    plan = {"project": os.path.basename(os.path.normpath(project)), "items": [
        {"scene": None, "asset_type": "tts", "provider": "ElevenLabs", "model": s["model"],
         "requests": takes, "unit_basis": "character", "quantity": len(text) * takes}]}
    g = cost_gate.build_gate(plan, cost_gate.load_pricing(), project,
                             now or datetime.now().astimezone().replace(microsecond=0).isoformat())
    cost_gate.save_gate(g)
    return g


def approved_takes(gate_doc: Optional[Dict]) -> int:
    if not gate_doc or not cost_gate.generation_allowed(gate_doc):
        return 0
    return sum(int(i.get("requests") or 0) for i in gate_doc.get("items", []) if i.get("asset_type") == "tts")


def read_key(runner: Callable = subprocess.run) -> str:
    """API key from the macOS Keychain. Raises without echoing anything secret."""
    try:
        res = runner(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", KEYCHAIN_ACCOUNT, "-w"],
                     capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        raise TTSError("macOS Keychain is not available") from None
    key = (res.stdout or "").strip()
    if res.returncode != 0 or not key:
        raise TTSError("no ElevenLabs key in the Keychain (service %r, account %r); add it with "
                       "`security add-generic-password -s %s -a %s -w`"
                       % (KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT, KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT))
    return key


def _request(method: str, url: str, key: str, body: Optional[Dict] = None, opener=urllib.request.urlopen) -> Dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"xi-api-key": key, "Content-Type": "application/json",
                                          "Accept": "application/json"})
    try:
        with opener(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:          # message never includes request headers
        exc.close()
        raise TTSError("ElevenLabs %s %s failed: HTTP %s" % (method, url.split("?")[0], exc.code)) from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise TTSError("ElevenLabs %s %s failed: %s" % (method, url.split("?")[0], type(exc).__name__)) from None


def resolve_voice_id(s: Dict, key: str, opener=urllib.request.urlopen) -> str:
    if s["voice_id"]:
        return s["voice_id"]
    voices = _request("GET", API + "/voices", key, opener=opener).get("voices") or []
    hits = [v for v in voices if str(v.get("name", "")).split(" - ")[0].strip().lower() == s["voice"].lower()]
    if len(hits) != 1:
        raise TTSError("voice %r matched %d voices in the account; set narration_source.elevenlabs.voice_id"
                       % (s["voice"], len(hits)))
    return hits[0]["voice_id"]


def generate(project: str, *, key_reader: Callable = read_key, opener=urllib.request.urlopen,
             now: Optional[str] = None) -> Dict:
    """Generate (or reuse) the narration take. Writes the take files and updates meta.json."""
    from timing import adapter
    meta_path = os.path.join(project, "meta.json")
    with open(meta_path, encoding="utf-8") as fh:
        meta = json.load(fh)
    mode, _cfg, problems = source.resolve(meta)
    if mode != "elevenlabs":
        raise TTSError("narration_source.mode is %r: ElevenLabs is used only when it is selected" % mode)
    if problems:
        raise TTSError("; ".join(problems))
    text = source.script_text(project)
    if not text:
        raise TTSError("script.md has no '## Narration' section")
    s = settings(meta)
    existing = current_take(project, meta)
    if existing:
        return {"status": "reused", "take": existing, "paid_call": False}
    gate_doc = cost_gate.load_gate(s["cost_gate"]) if s["cost_gate"] else None
    allowed = approved_takes(gate_doc)
    if allowed == 0:
        raise TTSError("no approved cost gate for ElevenLabs narration (run tts-plan, then a human runs "
                       "`python3 costgate/cli.py approve`)")
    used = len(s["takes"])
    if used >= allowed:
        raise TTSError("all %d approved take(s) are used; a new take needs a new approval" % allowed)
    key = key_reader()
    voice_id = resolve_voice_id(s, key, opener=opener)
    body = {"text": text, "model_id": s["model"]}
    if s["voice_settings"]:
        body["voice_settings"] = s["voice_settings"]
    resp = _request("POST", "%s/text-to-speech/%s/with-timestamps?output_format=mp3_44100_128" % (API, voice_id),
                    key, body, opener=opener)
    del key
    audio = resp.get("audio_base64")
    if not audio:
        raise TTSError("ElevenLabs returned no audio")
    tkey = take_key(text, s)
    paths = _take_paths(tkey)
    os.makedirs(os.path.join(project, TAKES_DIR), exist_ok=True)
    with open(os.path.join(project, paths["file"]), "wb") as fh:
        fh.write(base64.b64decode(audio))
    doc = adapter.normalize("elevenlabs", {k: v for k, v in resp.items() if k != "audio_base64"})
    with open(os.path.join(project, paths["timings"]), "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2)
    when = now or datetime.now(timezone.utc).isoformat(timespec="seconds")
    record = {"key": tkey, "voice": s["voice"], "voice_id": voice_id, "model": s["model"],
              "characters": len(text), "cost_gate": s["cost_gate"], "generated_at": when,
              "file_sha256": source.sha256(os.path.join(project, paths["file"]))}
    with open(os.path.join(project, paths["record"]), "w", encoding="utf-8") as fh:
        json.dump(record, fh, ensure_ascii=False, indent=2)
    el = meta["narration_source"].setdefault("elevenlabs", {})
    el.setdefault("takes", []).append({"key": tkey, "file": paths["file"], "at": when})
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return {"status": "generated", "take": dict(paths, key=tkey), "paid_call": True,
            "takes_used": used + 1, "takes_approved": allowed}
