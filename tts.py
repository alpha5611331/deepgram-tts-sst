"""Text-to-speech with Deepgram Aura-2 (REST /v1/speak).

Long text is split into chunks under Deepgram's 2000-character limit, synthesised as
16-bit PCM and joined into one file. Output format follows the extension:
.wav is written directly; .mp3/.ogg/.flac/... need ffmpeg on PATH.

Standard library only.
API key: DEEPGRAM_API_KEY, or a KEY=VALUE env file (--env-file, default .deepgram.env or .env next to this script).

Examples:
  python tts.py "Hello there." -o hello.wav
  python tts.py -f script.txt -o narration.mp3 --voice aura-2-orion-en --speed 1.1
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path

from stt import api_key

API = "https://api.deepgram.com/v1/speak"
MAX_CHARS = 1900  # Deepgram limit is 2000 characters per request
RATE = 24000


def chunks(text: str, limit: int = MAX_CHARS) -> list[str]:
    """Split on paragraph, then sentence, then word boundaries."""
    text = re.sub(r"[ \t]+", " ", text).strip()
    out, cur = [], ""
    for sent in re.split(r"(?<=[.!?。！？])\s+|\n\s*\n", text):
        sent = sent.strip()
        while len(sent) > limit:  # a single overlong sentence: cut at the last space
            cut = sent.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            if cur:
                out.append(cur)
                cur = ""
            out.append(sent[:cut].strip())
            sent = sent[cut:].strip()
        if not sent:
            continue
        if cur and len(cur) + 1 + len(sent) > limit:
            out.append(cur)
            cur = sent
        else:
            cur = f"{cur} {sent}".strip()
    if cur:
        out.append(cur)
    return out


def speak(text: str, key: str, voice: str, speed: float | None) -> bytes:
    params = {"model": voice, "encoding": "linear16", "sample_rate": RATE, "container": "none"}
    if speed:
        params["speed"] = speed
    req = urllib.request.Request(
        API + "?" + urllib.parse.urlencode(params),
        data=json.dumps({"text": text}).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Token {key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        sys.exit(f"Deepgram HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:500]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("text", nargs="?", help="text to speak (or use -f, or pipe on stdin)")
    ap.add_argument("-f", "--file", type=Path, help="read the text from a UTF-8 file")
    ap.add_argument("-o", "--out", type=Path, default=Path("tts.wav"), help="output audio file (default tts.wav)")
    ap.add_argument("-v", "--voice", default="aura-2-thalia-en", help="Aura voice model, e.g. aura-2-orion-en, aura-2-helena-en")
    ap.add_argument("--speed", type=float, help="speaking-rate multiplier (default 1.0)")
    ap.add_argument("--pause", type=float, default=0.25, help="silence in seconds between chunks")
    ap.add_argument("--env-file", type=Path)
    args = ap.parse_args()

    if args.file:
        text = args.file.read_text(encoding="utf-8")
    elif args.text:
        text = args.text
    elif not sys.stdin.isatty():
        text = sys.stdin.read()
    else:
        ap.error("give text, -f FILE, or pipe text on stdin")

    parts = chunks(text)
    if not parts:
        sys.exit("Nothing to say: the text is empty")
    key = api_key(args.env_file)
    gap = b"\x00\x00" * int(RATE * args.pause)

    pcm = bytearray()
    for i, part in enumerate(parts, 1):
        print(f"[tts] {i}/{len(parts)} {len(part)} chars -> {args.voice}", flush=True)
        if pcm:
            pcm += gap
        pcm += speak(part, key, args.voice, args.speed)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    ext = args.out.suffix.lower()
    with tempfile.TemporaryDirectory() as td:
        wav = args.out if ext == ".wav" else Path(td) / "tts.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(bytes(pcm))
        if ext != ".wav":
            if not shutil.which("ffmpeg"):
                sys.exit(f"ffmpeg is needed for {ext}; save as .wav instead")
            subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(wav), str(args.out)], check=True)
    print(f"[done] {args.out} - {len(pcm) / 2 / RATE:.1f}s")


if __name__ == "__main__":
    main()
