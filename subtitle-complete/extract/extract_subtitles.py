#!/usr/bin/env python3
"""Extract embedded text subtitles from videos and convert them to SRT."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

VIDEO_EXTENSIONS = {".mkv", ".mp4", ".m4v", ".mov", ".avi", ".webm", ".ts", ".m2ts"}
TEXT_CODECS = {"subrip", "srt", "ass", "ssa", "mov_text", "webvtt", "text"}
BITMAP_CODECS = {"hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle", "xsub"}


def collect_videos(paths: list[Path]) -> list[Path]:
    videos: list[Path] = []
    for path in paths:
        candidates = sorted(path.rglob("*")) if path.is_dir() else [path]
        for candidate in candidates:
            if candidate.is_file() and candidate.suffix.lower() in VIDEO_EXTENSIONS:
                videos.append(candidate)
    return videos


def subtitle_streams(video: Path) -> list[dict]:
    command = [
        "ffprobe", "-v", "error",
        "-select_streams", "s",
        "-show_entries", "stream=index,codec_name:stream_tags=language,title",
        "-of", "json",
        str(video),
    ]
    result = subprocess.run(command, text=True, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "ffprobe failed")
    return json.loads(result.stdout or "{}").get("streams", [])


def stream_label(stream: dict) -> str:
    tags = stream.get("tags") or {}
    language = tags.get("language") or "unknown"
    title = tags.get("title") or ""
    return f"stream {stream['index']}: {stream.get('codec_name')} [{language}] {title}".strip()


def choose_stream(streams: list[dict], preferred_language: str) -> dict | None:
    text_streams = [s for s in streams if s.get("codec_name") in TEXT_CODECS]
    if not text_streams:
        return None
    preferred = preferred_language.lower()
    aliases = {
        "fa": {"fa", "fas", "per", "persian", "farsi"},
        "en": {"en", "eng", "english"},
        "de": {"de", "deu", "ger", "german"},
        "ar": {"ar", "ara", "arabic"},
        "zh": {"zh", "zho", "chi", "chinese"},
        "ja": {"ja", "jpn", "japanese"},
        "ko": {"ko", "kor", "korean"},
    }.get(preferred, {preferred})

    def score(stream: dict) -> int:
        tags = stream.get("tags") or {}
        language = str(tags.get("language") or "").lower()
        title = str(tags.get("title") or "").lower()
        value = 0
        if language in aliases:
            value += 100
        if any(alias in title for alias in aliases):
            value += 40
        if stream.get("codec_name") in {"subrip", "srt"}:
            value += 10
        return value

    return max(text_streams, key=score)


def extract(video: Path, stream: dict, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / f"{video.stem}.srt"
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(video),
        "-map", f"0:{stream['index']}",
        "-c:s", "srt",
        str(output),
    ]
    result = subprocess.run(command, text=True, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "ffmpeg subtitle extraction failed")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract embedded subtitles as SRT.")
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("-o", "--output-dir", type=Path, default=Path("extracted-subtitles"))
    parser.add_argument("--language", default="fa", help="Preferred subtitle language code.")
    parser.add_argument("--all", action="store_true", help="Extract every text subtitle stream.")
    args = parser.parse_args()

    videos = collect_videos(args.inputs)
    if not videos:
        print("No video files found.", file=sys.stderr)
        return 2

    failures = 0
    for index, video in enumerate(videos, 1):
        print(f"\n[{index}/{len(videos)}] {video.name}")
        try:
            streams = subtitle_streams(video)
            if not streams:
                print("No embedded subtitle stream found.")
                failures += 1
                continue
            for stream in streams:
                print(" ", stream_label(stream))

            if args.all:
                selected = [s for s in streams if s.get("codec_name") in TEXT_CODECS]
            else:
                chosen = choose_stream(streams, args.language)
                selected = [chosen] if chosen else []

            if not selected:
                bitmap = [s for s in streams if s.get("codec_name") in BITMAP_CODECS]
                if bitmap:
                    print("Only bitmap subtitles (PGS/DVD) were found; OCR is required, direct SRT conversion is not possible.")
                else:
                    print("No supported text subtitle stream was found.")
                failures += 1
                continue

            for stream in selected:
                if args.all and len(selected) > 1:
                    tags = stream.get("tags") or {}
                    suffix = tags.get("language") or str(stream["index"])
                    output_dir = args.output_dir / suffix
                else:
                    output_dir = args.output_dir
                output = extract(video, stream, output_dir)
                print(f"Saved: {output}")
        except Exception as exc:
            failures += 1
            print(f"Failed: {exc}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
