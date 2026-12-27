#!/usr/bin/env python3
"""
Offline general subtitle generator.

Whisper transcribes the original audio with timestamps. A local Ollama model
then translates the transcript into the selected language and an SRT file is written beside
the output folder with exactly the same stem as the video.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v", ".ts"}
TIME_RE = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*"
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)
EPISODE_RE = re.compile(r"(?:s\d{1,2}\s*ep?|episode|ep|e)[ _.-]*(\d{1,3})", re.I)


@dataclass
class Cue:
    start: float
    end: float
    text: str


@dataclass
class Speech:
    start: float
    end: float
    text: str = ""
    no_speech_prob: float = 0.0
    avg_logprob: float = 0.0


def parse_srt(path: Path) -> list[Cue]:
    raw = path.read_bytes()
    text = None
    for encoding in ("utf-8-sig", "utf-8", "cp1256", "windows-1252"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            pass
    if text is None:
        text = raw.decode("utf-8", errors="replace")

    cues: list[Cue] = []
    for block in re.split(r"\r?\n\s*\r?\n", text.strip()):
        lines = [line.rstrip() for line in block.splitlines() if line.strip()]
        time_index = next((i for i, line in enumerate(lines) if TIME_RE.search(line)), None)
        if time_index is None:
            continue
        match = TIME_RE.search(lines[time_index])
        assert match
        g = match.groups()
        start = int(g[0]) * 3600 + int(g[1]) * 60 + int(g[2]) + int(g[3].ljust(3, "0")) / 1000
        end = int(g[4]) * 3600 + int(g[5]) * 60 + int(g[6]) + int(g[7].ljust(3, "0")) / 1000
        body = "\n".join(lines[time_index + 1 :]).strip()
        if body and end > start:
            cues.append(Cue(start, end, body))
    if not cues:
        raise ValueError(f"No subtitle cues found in {path}")
    return cues


def format_timestamp(seconds: float) -> str:
    total_ms = int(round(max(0.0, seconds) * 1000))
    h, rem = divmod(total_ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(cues: list[Cue], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    chunks = []
    for i, cue in enumerate(cues, 1):
        chunks.append(
            f"{i}\n{format_timestamp(cue.start)} --> {format_timestamp(cue.end)}\n{cue.text}\n"
        )
    output.write_text("\n".join(chunks), encoding="utf-8-sig")


def episode_number(path: Path) -> int | None:
    match = EPISODE_RE.search(path.stem)
    if match:
        return int(match.group(1))
    numbers = re.findall(r"\d{1,3}", path.stem)
    return int(numbers[-1]) if numbers else None


def collect_inputs(paths: list[Path]) -> tuple[list[Path], list[Path]]:
    videos: list[Path] = []
    subtitles: list[Path] = []
    for path in paths:
        candidates = sorted(path.rglob("*")) if path.is_dir() else [path]
        for child in candidates:
            if not child.is_file():
                continue
            if child.suffix.lower() in VIDEO_EXTENSIONS:
                videos.append(child)
            elif child.suffix.lower() == ".srt":
                subtitles.append(child)
    return videos, subtitles


def pair_files(videos: list[Path], subtitles: list[Path]) -> list[tuple[Path, Path]]:
    pairs: list[tuple[Path, Path]] = []
    used: set[Path] = set()
    by_stem = {s.stem.lower(): s for s in subtitles}
    by_episode: dict[int, list[Path]] = {}
    for subtitle in subtitles:
        ep = episode_number(subtitle)
        if ep is not None:
            by_episode.setdefault(ep, []).append(subtitle)

    for video in videos:
        subtitle = by_stem.get(video.stem.lower())
        if subtitle is None:
            ep = episode_number(video)
            candidates = [s for s in by_episode.get(ep, []) if s not in used] if ep is not None else []
            subtitle = candidates[0] if candidates else None
        if subtitle is not None and subtitle not in used:
            pairs.append((video, subtitle))
            used.add(subtitle)
    return pairs


def extract_audio(video: Path, wav_path: Path) -> None:
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(video), "-vn", "-ac", "1", "-ar", "16000",
        "-c:a", "pcm_s16le", str(wav_path),
    ]
    result = subprocess.run(command, text=True, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed for {video.name}:\n{result.stderr.strip()}")


WHISPER_CPP_URL = "https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip"
WHISPER_MODEL_URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin"


def download_file(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    print(f"Downloading {destination.name}...", flush=True)
    with urllib.request.urlopen(url, timeout=120) as response, temporary.open("wb") as output:
        total = int(response.headers.get("Content-Length") or 0)
        downloaded = 0
        last_percent = -10
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            output.write(chunk)
            downloaded += len(chunk)
            if total:
                percent = int(downloaded * 100 / total)
                if percent >= last_percent + 10:
                    print(f"  {percent}%", flush=True)
                    last_percent = percent
    temporary.replace(destination)


def ensure_whisper_cpp() -> tuple[Path, Path]:
    """Download the standalone whisper.cpp CPU build and quantized model once."""
    base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "MuseSubtitleAI" / "whispercpp"
    base.mkdir(parents=True, exist_ok=True)
    executable = next(base.rglob("whisper-cli.exe"), None)
    if executable is None:
        archive = base / "whisper-bin-x64.zip"
        download_file(WHISPER_CPP_URL, archive)
        with zipfile.ZipFile(archive) as zipped:
            zipped.extractall(base)
        executable = next(base.rglob("whisper-cli.exe"), None)
        if executable is None:
            raise RuntimeError("whisper-cli.exe was not found after extracting whisper.cpp")
    model = base / "ggml-large-v3-turbo-q5_0.bin"
    if not model.exists() or model.stat().st_size < 100_000_000:
        download_file(WHISPER_MODEL_URL, model)
    print(f"Whisper.cpp ready: {executable}", flush=True)
    return executable, model


def cache_path(video: Path, cache_dir: Path, model_name: str) -> Path:
    stat = video.stat()
    key = hashlib.sha256(
        f"{video.resolve()}|{stat.st_size}|{int(stat.st_mtime)}|whispercpp-{model_name}".encode()
    ).hexdigest()[:20]
    return cache_dir / f"{video.stem}-{key}.json"


def transcribe(video: Path, executable: Path, model_path: Path, cache_dir: Path, language: str | None) -> list[Speech]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = cache_path(video, cache_dir, model_path.name)
    if cached.exists():
        data = json.loads(cached.read_text(encoding="utf-8"))
        return [Speech(**item) for item in data]

    with tempfile.TemporaryDirectory(prefix="asr-sync-") as temp_dir:
        temp = Path(temp_dir)
        wav_path = temp / "audio.wav"
        extract_audio(video, wav_path)
        output_base = temp / "transcript"
        command = [
            str(executable),
            "-m", str(model_path),
            "-f", str(wav_path),
            "-l", language or "auto",
            "-t", str(max(4, min(12, (os.cpu_count() or 8) - 2))),
            "-bs", "5",
            "-osrt",
            "-of", str(output_base),
            "-pp",
        ]
        print("Running whisper.cpp...", flush=True)
        result = subprocess.run(command, text=True, capture_output=True)
        if result.returncode != 0:
            raise RuntimeError(
                f"whisper.cpp failed with code {result.returncode}:\n"
                f"{result.stdout[-2000:]}\n{result.stderr[-2000:]}"
            )
        transcript = output_base.with_suffix(".srt")
        if not transcript.exists():
            raise RuntimeError("whisper.cpp did not create a transcript")
        speech = [
            Speech(start=cue.start, end=cue.end, text=cue.text)
            for cue in parse_srt(transcript)
        ]
        print(f"Speech segments: {len(speech)}", flush=True)

    cached.write_text(
        json.dumps([item.__dict__ for item in speech], ensure_ascii=False),
        encoding="utf-8",
    )
    return speech


def reliable_speech(speech: list[Speech]) -> list[Speech]:
    filtered = [
        item for item in speech
        if item.end > item.start and item.no_speech_prob < 0.65 and item.avg_logprob > -1.4
    ]
    return filtered or speech


def merged_intervals(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    result: list[tuple[float, float]] = []
    for start, end in sorted(intervals):
        if result and start <= result[-1][1]:
            result[-1] = (result[-1][0], max(result[-1][1], end))
        else:
            result.append((start, end))
    return result


GLOSSARY = {
    "李星云": "لی شینگ‌یون",
    "陆林轩": "لو لین‌شوان",
    "姬如雪": "جی رو‌شوئه",
    "张子凡": "ژانگ زی‌فان",
    "袁天罡": "یوان تیان‌گانگ",
    "阳叔子": "یانگ شو‌زی",
    "陆佑劫": "لو یو‌جی",
    "不良人": "آدم‌بدها",
    "龙泉剑": "شمشیر لونگ‌چوان",
    "龙泉": "لونگ‌چوان",
    "玄冥教": "فرقه شوان‌مینگ",
    "通文馆": "تونگ‌ون‌گوان",
    "幻音坊": "هوان‌یین‌فانگ",
    "女帝": "ملکه",
    "朱温": "ژو ون",
    "李克用": "لی که‌یونگ",
    "孟婆": "مِنگ‌پو",
    "黑白无常": "سیاه‌وسفید بی‌ثبات",
}


def merge_speech(speech: list[Speech]) -> list[Speech]:
    """Merge tiny ASR fragments into translation-friendly dialogue units."""
    merged: list[Speech] = []
    for item in speech:
        if (
            merged
            and item.start - merged[-1].end <= 0.65
            and item.end - merged[-1].start <= 7.0
            and len(merged[-1].text) + len(item.text) <= 55
        ):
            previous = merged[-1]
            merged[-1] = Speech(
                start=previous.start,
                end=item.end,
                text=previous.text.rstrip() + item.text.lstrip(),
                no_speech_prob=min(previous.no_speech_prob, item.no_speech_prob),
                avg_logprob=(previous.avg_logprob + item.avg_logprob) / 2,
            )
        else:
            merged.append(item)
    return merged


def ollama_translate_batch(
    texts: list[str],
    model: str,
    ollama_url: str,
    previous_context: list[str],
    target_language: str = "Persian",
    use_glossary: bool = True,
) -> list[str]:
    glossary = (
        "\n".join(f"{source} = {target}" for source, target in GLOSSARY.items())
        if use_glossary
        else "(none)"
    )
    numbered = "\n".join(f"{i + 1}. {text}" for i, text in enumerate(texts))
    context = "\n".join(previous_context[-6:]) or "(none)"
    prompt = f"""You are translating film or series dialogue into natural {target_language} subtitles.

Rules:
- Translate meaning and tone, not word by word.
- Preserve the tone and atmosphere, but use clear natural {target_language}.
- Preserve names exactly according to the glossary.
- Do not add explanations, speaker labels, notes, or dialogue that is not present.
- Return exactly {len(texts)} translations, in the same order.
- Each translation must be one subtitle, concise enough to read quickly.
- Output JSON only in this exact shape: {{"translations": ["...", "..."]}}

Glossary:
{glossary}

Previous source-language context (for continuity only; do not translate it again):
{context}

Translate these lines:
{numbered}
"""
    payload = json.dumps(
        {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.2, "num_ctx": 8192},
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{ollama_url.rstrip('/')}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(
            "Could not reach Ollama. Make sure Ollama is installed and running."
        ) from exc

    raw = result.get("response", "").strip()
    try:
        parsed = json.loads(raw)
        translations = parsed["translations"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise RuntimeError(f"Translation model returned invalid JSON: {raw[:300]}") from exc
    if not isinstance(translations, list) or len(translations) != len(texts):
        raise RuntimeError(
            f"Translation count mismatch: expected {len(texts)}, got "
            f"{len(translations) if isinstance(translations, list) else 'invalid'}"
        )
    return [str(item).strip() for item in translations]



def ollama_edit_batch(
    texts: list[str],
    drafts: list[str],
    model: str,
    ollama_url: str,
    previous_context: list[str],
    target_language: str,
    use_glossary: bool,
) -> list[str]:
    glossary = (
        "\n".join(f"{source} = {target}" for source, target in GLOSSARY.items())
        if use_glossary
        else "(none)"
    )
    pairs = "\n".join(
        f"{i + 1}. SOURCE: {source}\n   DRAFT: {draft}"
        for i, (source, draft) in enumerate(zip(texts, drafts))
    )
    context = "\n".join(previous_context[-6:]) or "(none)"
    prompt = f"""You are a professional subtitle editor working into {target_language}.

Revise each draft translation against its source line:
- Correct mistranslations, omitted meaning, and unnatural wording.
- Preserve character voice, emotion, humour, idioms, and genre atmosphere.
- Use fluent, concise subtitle language that can be read quickly.
- Keep names exactly according to the glossary.
- Do not add explanations, speaker labels, or new dialogue.
- Return exactly {len(texts)} revised translations in the same order.
- Output JSON only: {{"translations": ["...", "..."]}}

Glossary:
{glossary}

Previous source context:
{context}

Source and draft pairs:
{pairs}
"""
    payload = json.dumps(
        {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.15, "num_ctx": 8192},
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{ollama_url.rstrip('/')}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        result = json.loads(response.read().decode("utf-8"))
    parsed = json.loads(result.get("response", ""))
    translations = parsed["translations"]
    if not isinstance(translations, list) or len(translations) != len(texts):
        raise RuntimeError("Editor returned the wrong number of translations")
    return [str(item).strip() for item in translations]


def translate_speech(
    speech: list[Speech],
    model: str,
    ollama_url: str,
    batch_size: int = 18,
    target_language: str = "Persian",
    use_glossary: bool = True,
    professional: bool = False,
) -> list[str]:
    translations: list[str] = []
    texts = [item.text for item in speech]
    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        print(f"Translating lines {start + 1}-{start + len(batch)} of {len(texts)}...")
        try:
            translated = ollama_translate_batch(
                batch, model, ollama_url, texts[max(0, start - 6) : start], target_language, use_glossary
            )
        except RuntimeError:
            if len(batch) == 1:
                raise
            # Smaller batches are much more reliable if the model miscounts.
            translated = []
            for offset, text in enumerate(batch):
                translated.extend(
                    ollama_translate_batch(
                        [text],
                        model,
                        ollama_url,
                        texts[max(0, start + offset - 6) : start + offset],
                        target_language,
                        use_glossary,
                    )
                )
        if professional:
            print(f"Professional editing lines {start + 1}-{start + len(batch)}...")
            try:
                translated = ollama_edit_batch(
                    batch,
                    translated,
                    model,
                    ollama_url,
                    texts[max(0, start - 6) : start],
                    target_language,
                    use_glossary,
                )
            except Exception as exc:
                print(f"Editor pass failed for this batch; keeping draft: {exc}")
        translations.extend(translated)
    return translations


def wrap_persian(text: str, width: int = 42) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= width:
        return text
    lines = textwrap.wrap(text, width=width, break_long_words=False, break_on_hyphens=False)
    return "\n".join(lines[:2]) if len(lines) <= 2 else "\n".join(
        [lines[0], " ".join(lines[1:])]
    )


def split_long_cue(start: float, end: float, text: str) -> list[Cue]:
    """Split very long translations proportionally across the speech duration."""
    clean = re.sub(r"\s+", " ", text).strip()
    duration = end - start
    if len(clean) <= 88 or duration < 4.0:
        return [Cue(start, end, wrap_persian(clean))]

    words = clean.split()
    parts_count = min(3, max(2, math.ceil(len(clean) / 76)))
    chunks: list[str] = []
    current: list[str] = []
    target = len(clean) / parts_count
    for word in words:
        current.append(word)
        if len(" ".join(current)) >= target and len(chunks) < parts_count - 1:
            chunks.append(" ".join(current))
            current = []
    if current:
        chunks.append(" ".join(current))

    total_chars = sum(len(chunk) for chunk in chunks)
    cues: list[Cue] = []
    cursor = start
    for index, chunk in enumerate(chunks):
        if index == len(chunks) - 1:
            chunk_end = end
        else:
            chunk_end = cursor + duration * (len(chunk) / total_chars)
        cues.append(Cue(cursor, chunk_end, wrap_persian(chunk)))
        cursor = chunk_end + 0.04
    return cues


def build_cues(speech: list[Speech], translations: list[str]) -> list[Cue]:
    cues: list[Cue] = []
    for item, translation in zip(speech, translations):
        if not translation:
            continue
        end = max(item.end, item.start + 0.8)
        cues.extend(split_long_cue(item.start, end, translation))
    return cues


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate subtitles from video audio, fully offline."
    )
    parser.add_argument("inputs", nargs="+", type=Path, help="Video file(s) or a folder containing videos.")
    parser.add_argument("-o", "--output-dir", type=Path, default=Path("generated-subtitles"))
    parser.add_argument("--whisper-model", default="large-v3-turbo")
    parser.add_argument("--translation-model", default="qwen3:8b")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--device", choices=("auto", "cuda", "cpu"), default="auto")
    parser.add_argument("--language", default="auto", help="Audio language code; use 'auto' to detect.")
    parser.add_argument("--target-language", default="Persian", help="Subtitle language name.")
    parser.add_argument("--glossary", choices=("hua-jianghu", "none"), default="none")
    parser.add_argument("--professional", action="store_true", help="Add a second professional editing pass.")
    args = parser.parse_args()

    videos, _ = collect_inputs(args.inputs)
    if not videos:
        print("No video files found.", file=sys.stderr)
        return 2

    print(f"Found {len(videos)} video(s).")
    executable, model_path = ensure_whisper_cpp()
    language = None if args.language.lower() == "auto" else args.language
    cache_dir = Path(__file__).resolve().parent / ".asr-cache"

    failures = 0
    for index, video in enumerate(videos, 1):
        print(f"\n[{index}/{len(videos)}] {video.name}")
        try:
            if model is None:
                executable, model_path = ensure_whisper_cpp()
            speech = reliable_speech(
                transcribe(video, executable, model_path, cache_dir, language)
            )
            if not speech:
                raise RuntimeError("Whisper found no speech in this video")
            speech = merge_speech(speech)
            translations = translate_speech(
                speech,
                args.translation_model,
                args.ollama_url,
                target_language=args.target_language,
                use_glossary=args.glossary == "hua-jianghu",
                professional=args.professional,
            )
            cues = build_cues(speech, translations)
            output = args.output_dir / f"{video.stem}.srt"
            write_srt(cues, output)
            print(f"Saved {args.target_language} subtitle: {output} ({len(cues)} cues)")
        except Exception as exc:
            failures += 1
            print(f"Failed: {exc}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
