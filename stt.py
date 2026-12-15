"""Speech-to-text: transcribe and diarize an audio/video file with Deepgram (pre-recorded API, nova-3).

Writes into the output folder:
  <stem>.deepgram.json   raw API response (keep it: re-render with --from-json, no new API call)
  <stem>.raw.studio.md          speaker turns with timestamps, as recognised

Standard library only; needs ffmpeg on PATH for video or large files.
API key: DEEPGRAM_API_KEY, or a KEY=VALUE env file (--env-file, default .deepgram.env or .env next to this script).
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.deepgram.com/v1/listen"
HERE = Path(__file__).resolve().parent

DEFAULT_ENV = None  # .deepgram.env, then .env, next to this script


def api_key(env_file: Path | None) -> str:
    if os.environ.get("DEEPGRAM_API_KEY"):
        return os.environ["DEEPGRAM_API_KEY"].strip()
    files = [env_file] if env_file else [HERE / ".deepgram.env", HERE / ".env"]
    for f in files:
        if f.exists():
            for line in f.read_text(encoding="utf-8").splitlines():
                k, _, v = line.partition("=")
                if k.strip() == "DEEPGRAM_API_KEY" and v.strip():
                    return v.strip().strip('"').strip("'")
    sys.exit(f"No DEEPGRAM_API_KEY in the environment or {', '.join(map(str, files))}")


def to_audio(src: Path, tmp: Path) -> tuple[Path, str]:
    """Extract a small mono Opus track so videos and long WAVs upload fast."""
    if not shutil.which("ffmpeg"):
        return src, "application/octet-stream"
    out = tmp / "audio.ogg"
    cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
           "-c:a", "libopus", "-b:a", "32k", str(out)]
    subprocess.run(cmd, check=True)
    return out, "audio/ogg"


def transcribe(args) -> dict:
    params = [("model", args.model), ("diarize", "true"), ("utterances", "true"), ("smart_format", "true"),
              ("punctuate", "true"), ("filler_words", "false")]
    if args.language == "auto":
        params.append(("detect_language", "true"))
    else:
        params.append(("language", args.language))
    if args.utt_split:
        params.append(("utt_split", str(args.utt_split)))
    for term in [t.strip() for t in (args.keyterms or "").split(",") if t.strip()][:100]:
        params.append(("keyterm", term))
    url = API + "?" + urllib.parse.urlencode(params)

    with tempfile.TemporaryDirectory() as td:
        path, ctype = to_audio(args.media, Path(td))
        data = path.read_bytes()
        print(f"[upload] {len(data) / 1e6:.1f} MB -> Deepgram {args.model}", flush=True)
        req = urllib.request.Request(url, data=data, method="POST", headers={
            "Authorization": f"Token {api_key(args.env_file)}", "Content-Type": ctype})
        try:
            with urllib.request.urlopen(req, timeout=3600) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            sys.exit(f"Deepgram HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:500]}")


def ts(sec: float) -> str:
    t = int(max(0.0, sec or 0.0))
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02}:{s:02}" if h else f"{m:02}:{s:02}"


def render(resp: dict, media: Path, out_md: Path, names: dict[str, str], title: str | None):
    utts = resp.get("results", {}).get("utterances") or []
    meta = resp.get("metadata", {})
    duration = meta.get("duration") or (utts[-1]["end"] if utts else 0)

    turns = []
    for u in utts:
        text = (u.get("transcript") or "").strip()
        if not text:
            continue
        raw = f"SPEAKER_{int(u.get('speaker', 0)):02}"
        spk = names.get(raw, raw)
        if turns and turns[-1]["speaker"] == spk and u["start"] - turns[-1]["end"] < 2.0:
            turns[-1]["text"] += " " + text
            turns[-1]["end"] = u["end"]
        else:
            turns.append({"speaker": spk, "start": u["start"], "end": u["end"], "text": text})

    speakers = sorted({t["speaker"] for t in turns})
    model = (meta.get("model_info") or {})
    model_name = next(iter(model.values()), {}).get("arch", "deepgram") if model else "deepgram"
    lines = [
        f"# {title or media.name}",
        "",
        f"- Source: {media.name}",
        f"- Duration: {ts(duration)}",
        f"- Speakers: {', '.join(speakers)}",
        f"- Transcribed with Deepgram ({model_name}) with speaker diarization; may contain errors.",
        "",
        "---",
        "",
    ]
    for t in turns:
        lines += [f"**[{ts(t['start'])}] {t['speaker']}:** {t['text']}", ""]
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print(f"[done] {out_md} - {len(turns)} turns, {ts(duration)}, speakers: {speakers}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("media", type=Path, help="audio or video file")
    ap.add_argument("-o", "--out-dir", type=Path, help="output folder (default: ./output/transcripts/<stem>)")
    ap.add_argument("--language", default="en", help="BCP-47 code such as en, en-US, de; 'multi' for code-switching; 'auto' to detect")
    ap.add_argument("--keyterms", help="comma-separated names and jargon to boost (nova-3, up to 100)")
    ap.add_argument("--model", default="nova-3")
    ap.add_argument("--utt-split", type=float, help="silence in seconds that splits utterances (Deepgram default 0.8)")
    ap.add_argument("--names", help='relabel speakers, e.g. "SPEAKER_00=Alice,SPEAKER_01=Bob"')
    ap.add_argument("--title", help="markdown heading")
    ap.add_argument("--from-json", action="store_true", help="re-render from the saved response; no API call")
    ap.add_argument("--env-file", type=Path, default=DEFAULT_ENV)
    args = ap.parse_args()

    stem = re.sub(r"\s*[\(\[][^)\]]*[\)\]]", "", args.media.stem).strip().replace(" ", "-") or "recording"
    out_dir = args.out_dir or Path.cwd() / "output" / "transcripts" / stem
    out_dir.mkdir(parents=True, exist_ok=True)
    js = out_dir / f"{stem}.deepgram.json"

    if args.from_json:
        resp = json.loads(js.read_text(encoding="utf-8"))
    else:
        if not args.media.exists():
            sys.exit(f"Not found: {args.media}")
        resp = transcribe(args)
        js.write_text(json.dumps(resp, ensure_ascii=False, indent=1), encoding="utf-8")

    names = dict(kv.split("=", 1) for kv in args.names.split(",")) if args.names else {}
    render(resp, args.media, out_dir / f"{stem}.raw.studio.md", names, args.title)


if __name__ == "__main__":
    main()
