# CONTENT_RULES.md — social short-form (TikTok / Instagram Reels)

Applies only to projects with `meta.json` → `"profile": "social-short"`. Everything
in the repository's `CONTENT_RULES.md` still applies; this file adds the social rules
and one scoped change for spoken narration. Other workflows are unaffected.

## Narration (spoken)

- Professional, **regionally neutral Arabic** close to the audience's own speech (for
  example Saudi-neutral for a Gulf audience): natural spoken phrasing understood across
  the region. Calm, confident, clear. Set the variety in `BRIEF.md`.
- No strong regional dialect, no slang, no forced colloquial spellings.
- Pace: never rushed to fit a duration. The preset's `max_narration_wps` is the
  ceiling; cut a beat or ask for a duration exception instead of speeding up.
- Voice source (`meta.json` → `narration_source`): `my_voice` (your own recording,
  default), `elevenlabs` (Adeeb by default, behind the Cost Gate) or `none`. The
  recording's words are never edited or replaced. Every voice file has a `sources.md` row.

## On-screen text

- Headlines, labels, numbers and credits: Modern Standard Arabic per `CONTENT_RULES.md`.
- Burned-in subtitles of narration: the spoken words in standard Arabic spelling,
  word-synced; at most 2 lines and 42 characters per line (`.pub-subtitle`).
- No tashkeel; the banned standalone word rule applies (`tools/check-tashkeel.py`).
- Latin names and numbers inside Arabic: `<bdi>`, `.lat` or `.num`.

## Publisher voice

The publisher's tone, preferred and banned words and CTA verbs belong to the publisher,
not to this template: keep them in the publisher's own notes (for example a `VOICE.md`
next to its `brand.json`) and apply them in `script.md`. Defaults that hold for any
publisher:

- Start from the problem, short sentences, logic over emotion.
- No hype superlatives («الأفضل»، «المضمون»، «ثوري»، «سحري»، «نجاح مؤكد»، «فرصة العمر»),
  no fear, few exclamation marks.
- A CTA is one specific verb phrase. Never «اضغط هنا»، «اعرف المزيد».

## Third-party subjects

- Facts, names and qualifiers follow `CONTENT_RULES.md` §Accuracy; the subject's brand
  never changes wording or facts, and the video must not look like the company's
  own publication (`brands/README.md`).
- The publisher appears as the publisher only: font, handle, subtitle band, end card, cover.

## Hook and length

- The first 2 seconds carry a meaningful **visual** hook. No logo introduction,
  greeting, channel name or «في هذا الفيديو».
- Length follows the idea: target 25 s, preferred 15–30 s, standard maximum 30 s.
  Do not pad a short idea; do not cut essential context to fit.
