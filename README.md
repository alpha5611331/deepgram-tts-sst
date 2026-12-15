# deepgram-tts-sst

Deepgram speech-to-text and text-to-speech scripts. Python 3.10+, standard library only
(no `pip install` needed); `ffmpeg` on PATH for video input and non-WAV output.

## API key

Put your key in `.deepgram.env` or `.env` next to the scripts (both are ignored by git),
or set `DEEPGRAM_API_KEY` in the environment:

```
DEEPGRAM_API_KEY=...
```

## Speech-to-text — `stt.py`

Transcribes an audio or video file with nova-3, with speaker diarization and smart formatting.

```
python stt.py meeting.mp4 --language en --keyterms "Alice, Bob, Kubernetes"
python stt.py meeting.mp4 --from-json --names "SPEAKER_00=Alice,SPEAKER_01=Bob" --title "Weekly sync"
```

Writes `./output/transcripts/<stem>/<stem>.deepgram.json` (raw response) and
`<stem>.raw.studio.md` (speaker turns with timestamps). `-o` picks another folder;
`--from-json` re-renders from the saved response without a new API call.
`--language` takes a BCP-47 code, `multi` for code-switching, or `auto`.

## Text-to-speech — `tts.py`

Synthesises text with an Aura-2 voice. Long text is chunked under the 2000-character
request limit and joined into one file.

```
python tts.py "Hello there." -o hello.wav
python tts.py -f script.txt -o narration.mp3 --voice aura-2-orion-en --speed 1.1
echo Hi | python tts.py -o hi.wav
```

Voices: `aura-2-thalia-en`, `aura-2-orion-en`, `aura-2-helena-en`, ... — see the
[Deepgram voice list](https://developers.deepgram.com/docs/tts-models).

## Windows launchers

`stt.bat` and `tts.bat` pass their arguments to the scripts using the Python in `%VENV%`,
which defaults to `..\facefusion\.venv`:

```
tts.bat "Hello there." -o hello.wav
set VENV=C:\path\to\other\.venv & stt.bat meeting.mp4
```
