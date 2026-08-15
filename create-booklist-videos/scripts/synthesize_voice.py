#!/usr/bin/env python3
"""Synthesize recoverable Mandarin narration with an installed edge-tts command."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def clean_markdown(path: Path) -> str:
    lines: list[str] = []
    in_fence = False
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or not line or line.startswith("#"):
            continue
        line = re.sub(r"^[-*+]\s+", "", line)
        line = re.sub(r"^\d+[.)]\s+", "", line)
        line = re.sub(r"\[(?:画面|音效|停顿|备注|BGM)[^]]*\]", "", line)
        line = re.sub(r"[*_`>]", "", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def extract_segments(path: Path) -> list[tuple[str, str]]:
    if not path.is_file():
        raise SystemExit(f"Input text does not exist: {path}")
    segments: list[tuple[str, str]] = []
    if path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = set(reader.fieldnames or [])
            if "narration" not in fields:
                raise SystemExit("CSV input must contain a narration column")
            for index, row in enumerate(reader, 1):
                text = re.sub(r"\s+", " ", (row.get("narration") or "").strip())
                if text:
                    segment_id = (row.get("segment_id") or f"S{index:03d}").strip()
                    segments.append((segment_id, text))
    else:
        segments.append(("full", clean_markdown(path)))
    segments = [(name, text.strip()) for name, text in segments if len(text.strip()) >= 2]
    if not segments or sum(len(text) for _, text in segments) < 5:
        raise SystemExit("No usable narration text found")
    return segments


def audio_is_valid(path: Path, ffprobe: str | None) -> bool:
    if not path.is_file() or path.stat().st_size == 0:
        return False
    if not ffprobe:
        return True
    result = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        text=True, capture_output=True,
    )
    try:
        return result.returncode == 0 and float(result.stdout.strip()) > 0
    except ValueError:
        return False


def safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", value) or "segment"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Prefer script CSV; Markdown/text is one segment")
    parser.add_argument("output", type=Path, help="Output MP3 path")
    parser.add_argument("--voice", default="zh-CN-XiaoxiaoNeural")
    parser.add_argument("--rate", default="+0%", help="edge-tts rate, e.g. -10%")
    parser.add_argument("--pitch", default="+0Hz")
    parser.add_argument("--volume", default="+0%")
    parser.add_argument("--force", action="store_true", help="Regenerate cached segments")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    segments = extract_segments(args.input)
    total_characters = sum(len(text) for _, text in segments)
    edge_tts = shutil.which("edge-tts") or "edge-tts"
    base_command = [
        edge_tts, "--voice", args.voice, "--rate", args.rate,
        "--pitch", args.pitch, "--volume", args.volume,
    ]
    if args.dry_run:
        print(f"Segments: {len(segments)} | Characters: {total_characters}")
        print("Command per uncached segment: " + " ".join(base_command + ["--file TEXT.txt", "--write-media SEGMENT.mp3"]))
        return

    resolved_edge_tts = shutil.which("edge-tts")
    if not resolved_edge_tts:
        raise SystemExit(
            "edge-tts is not installed. Install it in the active environment or use another "
            "available speech provider, then pass the resulting audio to render_video.py."
        )
    base_command[0] = resolved_edge_tts
    ffprobe = shutil.which("ffprobe")
    ffmpeg = shutil.which("ffmpeg")
    if len(segments) > 1 and not ffmpeg:
        raise SystemExit("ffmpeg is required to concatenate segmented narration")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    cache_dir = args.output.parent / f"{args.output.stem}_segments"
    cache_dir.mkdir(parents=True, exist_ok=True)
    completed: list[tuple[str, str, Path]] = []

    for segment_id, text in segments:
        key = hashlib.sha256(
            f"{args.voice}|{args.rate}|{args.pitch}|{args.volume}|{text}".encode("utf-8")
        ).hexdigest()[:16]
        cached = cache_dir / f"{safe_name(segment_id)}_{key}.mp3"
        if args.force or not audio_is_valid(cached, ffprobe):
            with tempfile.TemporaryDirectory(prefix="book-video-tts-segment-") as temp_value:
                temp_dir = Path(temp_value)
                text_path = temp_dir / "text.txt"
                temp_audio = temp_dir / "audio.mp3"
                text_path.write_text(text, encoding="utf-8")
                result = subprocess.run(
                    base_command + ["--file", str(text_path), "--write-media", str(temp_audio)],
                    text=True, capture_output=True,
                )
                if result.returncode != 0:
                    print(result.stdout, file=sys.stderr)
                    print(result.stderr, file=sys.stderr)
                    raise SystemExit(
                        f"edge-tts failed for {segment_id}; completed segment cache was preserved"
                    )
                if not audio_is_valid(temp_audio, ffprobe):
                    raise SystemExit(
                        f"TTS media validation failed for {segment_id}; previous output was preserved"
                    )
                temp_audio.replace(cached)
        completed.append((segment_id, text, cached))

    with tempfile.TemporaryDirectory(prefix="book-video-tts-final-") as temp_value:
        temp_dir = Path(temp_value)
        temp_output = temp_dir / "narration.mp3"
        if len(completed) == 1:
            shutil.copy2(completed[0][2], temp_output)
        else:
            concat = temp_dir / "concat.txt"
            concat.write_text(
                "".join(f"file '{path.as_posix()}'\n" for _, _, path in completed),
                encoding="utf-8",
            )
            result = subprocess.run(
                [ffmpeg, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat),
                 "-c:a", "libmp3lame", "-b:a", "192k", str(temp_output)],
                text=True, capture_output=True,
            )
            if result.returncode != 0:
                print(result.stderr, file=sys.stderr)
                raise SystemExit("Could not concatenate narration segments; cache was preserved")
        if not audio_is_valid(temp_output, ffprobe):
            raise SystemExit("Final narration failed media validation; previous output was preserved")
        temp_output.replace(args.output)

    manifest = {
        "output": str(args.output.resolve()),
        "voice": args.voice,
        "rate": args.rate,
        "pitch": args.pitch,
        "volume": args.volume,
        "segments": [
            {"segment_id": segment_id, "characters": len(text), "cache_file": str(path)}
            for segment_id, text, path in completed
        ],
    }
    (args.output.parent / f"{args.output.stem}_segments.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Created: {args.output.resolve()} ({len(completed)} recoverable segment(s))")


if __name__ == "__main__":
    main()
