# templates/social-short-ar — TikTok and Instagram Reels

Social short-form path for Motion Studio. It extends `VIDEO_WORKFLOW.md`; it does
not replace it. Every step there still applies; this file lists only what differs.
A project opts in with `meta.json` → `"profile": "social-short"`; nothing here
affects other projects.

Visual standard (shots, light, panels, motion): `VISUAL_DIRECTION.md` — read before
the storyboard.

## Defaults

| Rule |
|---|
| The publisher (the account that posts the video) is a profile folder `assets/brand/<id>/`: font, handle, logos, palette. A third-party subject keeps its own identity. |
| Verified original logo and font files only (byte-identical to the profile's `SHA256SUMS`). |
| Narration in professional, regionally neutral Arabic (`CONTENT_RULES.md` in this folder). |
| No default music, no sound logo; audio is chosen per subject. |
| Text stays inside the platform safe zones; unverified values stay provisional. |
| A meaningful visual hook in the first 2 s; no logo introduction. |
| Duration: target 25 s, preferred 15–30 s, standard maximum 30 s. Over 30 s needs a justification and the user's approval. |
| AI-generated stills or clips only when the user asks for or approves them: no text, logos, faces or people in them; all text is an HTML layer; each file is a `sources.md` row marked ai-generated with the tool name. |

## Publisher profile

The repository ships one neutral profile, `assets/brand/example-publisher/`
(Alexandria, placeholder logos, `@your_handle`). Use your own:

```bash
cp -R assets/brand/example-publisher assets/brand/<your-id>
# edit brand.json: "id": "<your-id>", company, tokens, typography, logoRules.handle;
# replace logo/ and fonts/ (keep the font licence), update SOURCES.md, then:
cd assets/brand/<your-id> && find logo fonts -type f ! -name '*.txt' | sort | xargs sha256sum > SHA256SUMS
```

Every folder under `assets/brand/` other than `example-publisher` is ignored by git,
so a personal identity stays on your machine (keep it in a private repository if you
want a backup). `brand.json` → `publisherChecks` sets the logo rules; the defaults are
in `design/publisher.py`:

| Key | Default | Meaning |
|---|---|---|
| `logoKinds` | lockup-horizontal, lockup-stacked, avatar, mark | file-name prefixes, most specific first |
| `logoMin` | lockup-horizontal 333 px wide, lockup-stacked 266 px wide, mark 67 px tall, avatar 67 px tall | minimum rendered size at 1080 wide |
| `markShare` | mark.svg 1.0, mark.png 0.64, lockup-horizontal.png 1.0, lockup-stacked.png 0.5, avatar.png none | share of the file height that is the mark (clear space is measured from it; none = no clear-space rule) |
| `clearSpaceU` | 0.2 | clear space unit, as a share of the mark height |
| `colorVariantMinBg` / `whiteVariantMaxBg` | 179 / 110 | field luma for the color and the -white variants |

`studio/tests/test_platforms.py` checks every profile present: hashes, recorded files,
bundled font licence, and `markShare` against the files.

## Steps (deltas to VIDEO_WORKFLOW.md)

1. **Init** as `VIDEO_WORKFLOW.md` §1 with `--resolution=portrait`, then (with your
   publisher id in `PUB`):

   ```bash
   T=templates/tech-news-ar; S=templates/social-short-ar; P=videos/<slug>; PUB=example-publisher
   cp $S/starter-social.html $P/index.html
   cp $T/research.md $T/sources.md $P/
   cp $S/storyboard.md $S/BRIEF.md $S/script.md $P/
   cp -R $T/lib $P/lib && cp $S/lib/social.css $P/lib/
   mkdir -p $P/assets/fonts $P/assets/brand $P/tools && cp $T/tools/check-tashkeel.py $P/tools/
   cp assets/brand/$PUB/fonts/* $P/assets/fonts/
   python3 studio/cli.py social-preset $P tiktok instagram_reels --publisher $PUB
   python3 $T/tools/apply-brand.py assets/brand/$PUB/brand.json $P/index.html --as publisher
   ```

   `social-preset` fills `meta.json` (profile, format, fps, platforms with duration
   policy, provisional safe zones, covers, and with `--publisher` the publisher and
   its font) without overwriting values the project already set. When the publisher
   font is not Alexandria, replace the `@font-face` rules in `index.html` with the
   profile's font files.
2. **Brief**: fill every line of `BRIEF.md` (audio, narration, end card are explicit).
3. **Brand** (step 7): the starter carries the example publisher in both blocks.
   - The publisher's own content: apply the publisher profile to both blocks
     (`apply-brand.py assets/brand/$PUB/brand.json $P/index.html`, then again with
     `--as publisher`).
   - Third-party subject: apply the subject profile to the brand block only,
     `python3 $T/tools/apply-brand.py $T/brands/<subject>.json $P/index.html`.
     Scenes use `--brand-*`; the font, handle, subtitle band, end card and cover use
     `--pub-*` / `.pub-*`.
   - Handle: replace `@your_handle` with the profile's `logoRules.handle`.
   - Logos: copy only what the video uses from `assets/brand/$PUB/logo/` into
     `$P/assets/brand/`, mark each `<img>` with `data-brand-logo` and an `id`, add a
     `sources.md` row. The build fails if a marked logo or the font files are not
     byte-identical to the profile's `SHA256SUMS`.
4. **Storyboard**: fill `## Hook` and `## Duration` before the beats.
5. **Build** from the storyboard. Text inside `--safe-*`.
6. **Production**: `python3 studio/cli.py production $P` (unchanged). Social projects add:
   build checks (publisher profile, font, asset hashes, duration policy, hook, narration
   source) and QA checks (platform safe zones in text safety, narration pace, hook
   timing, logo rules, handle readability, cover crop).
7. **Covers**: `python3 studio/cli.py covers $P` → `renders/covers/tiktok.png`,
   `instagram_reels.png` (1080×1920) and `instagram_reels-grid.png` (3:4, 1080×1440).
   Cover time: `outputs.platforms.<p>.cover.time_s`, default 2.0 s (the landed hook).

## Duration policy

Values live in `meta.json` → `outputs.platforms.<p>.duration` (from the presets), so
they can be tuned from retention analytics without code changes:

| Check | Severity |
|---|---|
| composition or `PLANNED_S` above `max_s` without an approved exception | ERROR |
| same, with an approved exception | INFO |
| `EXCEPTION:` filled in the storyboard but no approved `duration_exception` | ERROR |
| no `## Duration` block / `PLANNED_S` not a number / malformed policy | ERROR |
| composition below `preferred_s[0]` | WARNING (check the idea is complete; never pad) |
| `PLANNED_S` and composition differ by more than 1 s | WARNING |
| narration faster than `max_narration_wps` in a scene (word timings) | WARNING |
| distance from `target_s` | none: the target is guidance |

An exception is written by the user, never by the agent:

```json
"duration_exception": { "justification": "…", "approved_by": "<user>", "approved_at": "2026-10-16T12:00:00+03:00" }
```

## Safe zones

`outputs.platforms.<p>.safe_zone` = `{top, bottom, left, right, status, source}` in px
(`side` is accepted for both sides). Post-render text safety uses the union of the
enabled platforms. Text outside the zone is an ERROR whether the zone is provisional
or verified; set `source` (official URL + date) and `"verified"` once checked. Keep
`lib/social.css` `--safe-*` equal to the union.

## Narration source

`meta.json` → `narration_source.mode` selects one of three sources. There is no fallback
between them: a missing recording never turns into TTS.

| Mode | What it needs | Commands |
|---|---|---|
| `my_voice` (default) | your recording (WAV, MP3 or M4A, ≥ 1 s, ≥ 16 kHz, not silent) at `narration_source.my_voice.file` | `process-voice`, then `transcribe` |
| `elevenlabs` | a cost gate approved by a human; the key in the macOS Keychain (macOS only) | `tts-plan --takes N`, human `costgate/cli.py approve`, then `tts-generate` |
| `none` | nothing; captions and sound effects only | — |

```bash
python3 narration/cli.py set-source $P my_voice --file assets/audio/voice/source/<recording>.m4a
python3 narration/cli.py process-voice $P     # → assets/audio/voice/narration.wav (+ .processing.json)
python3 narration/cli.py transcribe $P        # → narration.word-timings.json (local whisper, no paid call)
python3 narration/cli.py source $P            # read-only status and findings
```

- **my_voice** processing: 70 Hz high-pass, light FFT noise reduction, −2 dB at 250 Hz,
  +1.5 dB at 4 kHz, two-pass linear loudness normalization to −16 LUFS (TP −1.5, LRA 11),
  −1 dBFS limiter, 48 kHz mono. The output keeps the recording's exact duration; the
  words are never cut, re-timed or replaced. Local transcription is used only to time
  captions; a recording that differs from `script.md` § Narration is a WARNING, and the
  captions follow what was said.
- **Mix level:** `process-voice` normalizes the mono voice to −16 LUFS. Played on both
  channels of the stereo master it measures about 3 LU louder, so set the narration
  `<audio>` gain to about `data-volume="0.79"` and confirm with the audio QA stage.
  This is a gain change only.
- **elevenlabs**: default voice Adeeb, model `eleven_v3` (`narration_source.elevenlabs`).
  The key lives only in the macOS Keychain; add it yourself in Terminal (it prompts, so
  the key never appears in a command line or chat):
  `security add-generic-password -s elevenlabs -a motion-studio -w`.
  `tts-plan` writes a cost-gate entry and calls nothing. The number of takes comes from
  the approved gate. A take is keyed by script text, voice, model and settings, so an
  unchanged script reuses the existing audio without a call.
- Build checks (`narration/source.py`): recording missing / invalid / not processed /
  modified after processing; no take for the current script; narration longer than the
  video; `<audio id="narration">` not pointing at the processed file or take; word
  timings missing (WARNING); a narration track in `none` mode.

## Hook Gate (technical) and hook review (editorial)

The Hook Gate checks mechanics only; it never scores a hook or predicts retention.

Composition markers, each on an element with an `id` (the production trace records them):
`data-hook-visual` on what carries the hook, `data-hook-line` on the hook line (when
`HOOK_LINE` is not `none`), `data-brand-logo` on every publisher logo `<img>`. The
handle is found by its text: the publisher profile's `logoRules.handle`.

| Stage | Check | Severity |
|---|---|---|
| build | `## Hook` block complete; `HOOK_TYPE` known; `LANDS_BY` ≤ 2.0 s; `PAYOFF_AT` after it and before the end; `HOOK_CLAIM` a filled claim in `research.md` or `none` | ERROR |
| build | first scene starts at 0; a `data-hook-visual` in it that is an image, footage, svg, canvas or `data-object` | ERROR |
| build | text-only hook scene without `meta.json` → `hook_text_only` {justification, approved_by, approved_at} | ERROR |
| build | logo in a scene starting before 2.0 s or outside any scene (logo introduction); generic opener («في هذا الفيديو»، «مرحبا»، …); markers without id; no handle | ERROR |
| QA | hook visual on screen at frame 0 (alpha ≥ 0.3); hook visual and line fully visible by `LANDS_BY`; no logo visible before 2.0 s | ERROR |
| QA | hook visual under 5% of the frame at 0 s | WARNING |
| QA | first frame empty (existing check, every project) | ERROR |

**Human hook review (Gate 2), required before publishing.** The reviewer writes:

```json
"hook_review": { "status": "approved", "reviewer": "<name>", "at": "2026-10-16T12:00:00+03:00",
  "answers": { "visual_carries_hook": true, "states_stake_or_question": true, "true_to_payoff": true,
               "readable_muted": true, "no_clickbait": true, "on_brand_tone": true },
  "note": "…" }
```

"approved" needs every answer true. QA reports `hook_review_pending` (INFO) until then,
and an invalid or rejected review as ERROR. `review/quality.py score(..., hook_review=<status>)`
caps a pending review at `minor_review_required` and a rejected one at `do_not_publish`.
A social run record carries `"profile": "social-short"` and `hook_review_status`;
`tools/check-run-record.py` refuses `ready_to_publish: true` unless it is `approved`.

## Brand checks

| Check | How | Severity |
|---|---|---|
| `meta.json` → `publisher` names a profile; `production.typography` is its font | build | ERROR |
| logo and font files byte-identical to the profile's `SHA256SUMS`; a verified logo used without `data-brand-logo`; `data-brand-logo` on anything but `<img>` | build | ERROR |
| logo minimum size (`publisherChecks.logoMin`) | rendered box (trace) | ERROR |
| clear space 1u (`clearSpaceU` of the mark's height) free of other pixels (≤ 0.5% for antialiasing) | rendered frame | ERROR |
| variant vs field: color version on luma ≥ `colorVariantMinBg`, white version on luma ≤ `whiteVariantMaxBg` | rendered frame | ERROR |
| handle readable whenever shown (≥ 0.95 opacity): contrast ≥ 3:1 (WCAG large text), line box ≥ 28 px | rendered frame, every second | ERROR |
| handle not shown at a sampled second | rendered frame | WARNING |
| Instagram cover: every visible text element inside the 3:4 grid crop (y 240–1680) | trace at the cover frame | ERROR |
| padding: a near-still hold ≥ `max_hold_s` (default 3.0 s, per platform in `duration`) | rendered frames | WARNING |

**Editorial criteria (human review, not automated):** one highlight element per frame,
no generic opening animation, the publisher recognisable without distracting from the
content, real footage never under the color logo, subject identity respected in
third-party coverage. Record them in `meta.json` → `editorial_review` (free form) when
useful; they are not a gate.

## Limitations

- Cover-crop and Hook Gate render checks see traced elements only (animated, or marked
  as above). Static text that is neither is not checked against the 3:4 crop.
- Contrast is measured on luma; two colors of similar luminance read as low contrast.
- Clear space is pixel-based: a white logo over textured dark footage reads as occupied,
  which matches the usual brand rule (white version only on a uniform dark field).
- Safe zones and the 3:4 grid crop are unverified platform facts (provisional).
