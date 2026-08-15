#!/usr/bin/env python3
"""Extract metadata, evenly sampled frames, and analysis audio from a reference video."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, text=True, capture_output=True)
    if result.returncode != 0:
        print(result.stdout, file=sys.stderr)
        print(result.stderr, file=sys.stderr)
        raise SystemExit(f"Command failed: {command[0]} (exit {result.returncode})")
    return result


def require(name: str) -> str:
    executable = shutil.which(name)
    if not executable:
        raise SystemExit(f"Required command is not installed: {name}")
    return executable


def resolve_input(value: str, output: Path) -> Path:
    local = Path(value).expanduser()
    if local.is_file():
        return local.resolve()
    if value.startswith(("http://", "https://")):
        yt_dlp = require("yt-dlp")
        source_key = hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]
        download_dir = output / "source" / source_key
        download_dir.mkdir(parents=True, exist_ok=True)
        template = str(download_dir / "reference.%(ext)s")
        run([
            yt_dlp, "--no-playlist", "--force-overwrites", "--write-info-json", "--write-subs", "--write-auto-subs",
            "--sub-langs", "zh.*,en.*", "--merge-output-format", "mp4", "-o", template, value,
        ])
        candidates = sorted(download_dir.glob("reference.*"))
        videos = [p for p in candidates if p.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm"}]
        if not videos:
            raise SystemExit("yt-dlp completed but no video file was found")
        return videos[0]
    raise SystemExit("Input must be an existing local video or a public URL")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Local video path or public URL")
    parser.add_argument("output", type=Path, help="Analysis output directory")
    parser.add_argument("--frames", type=int, default=12)
    parser.add_argument("--transcribe", action="store_true", help="Run installed whisper CLI")
    args = parser.parse_args()
    if not 3 <= args.frames <= 60:
        raise SystemExit("--frames must be between 3 and 60")

    ffmpeg = require("ffmpeg")
    ffprobe = require("ffprobe")
    output = args.output.resolve()
    frames_dir = output / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for stale_frame in frames_dir.glob("frame_*.jpg"):
        stale_frame.unlink()
    video = resolve_input(args.input, output)

    probe = run([
        ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(video),
    ])
    metadata = json.loads(probe.stdout)
    try:
        duration = float(metadata["format"]["duration"])
    except (KeyError, TypeError, ValueError) as exc:
        raise SystemExit("Could not determine reference video duration") from exc
    if duration <= 0:
        raise SystemExit("Reference video duration is zero")

    interval = duration / args.frames
    run([
        ffmpeg, "-y", "-v", "error", "-i", str(video),
        "-vf", f"fps=1/{interval:.8f},scale=720:-2", "-frames:v", str(args.frames),
        str(frames_dir / "frame_%03d.jpg"),
    ])
    hook_dir = output / "hook_frames"
    hook_dir.mkdir(parents=True, exist_ok=True)
    for stale_frame in hook_dir.glob("hook_*.jpg"):
        stale_frame.unlink()
    for seconds in (0.0, 0.5, 1.0, 2.0, 3.0):
        if seconds >= duration:
            continue
        run([
            ffmpeg, "-y", "-v", "error", "-ss", f"{seconds:.3f}", "-i", str(video),
            "-frames:v", "1", "-vf", "scale=720:-2", str(hook_dir / f"hook_{int(seconds * 1000):04d}ms.jpg"),
        ])
    audio = output / "analysis_audio.wav"
    if audio.exists():
        audio.unlink()
    audio_result = subprocess.run([
        ffmpeg, "-y", "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", str(audio),
    ], text=True, capture_output=True)
    if audio_result.returncode != 0:
        audio = None

    sidecars = [str(path) for path in sorted(video.parent.iterdir()) if path != video]
    public_metadata = None
    info_files = sorted(video.parent.glob("*.info.json"))
    if info_files:
        try:
            info = json.loads(info_files[0].read_text(encoding="utf-8"))
            public_metadata = {
                key: info.get(key) for key in (
                    "title", "uploader", "upload_date", "duration", "view_count",
                    "like_count", "comment_count", "webpage_url",
                )
            }
        except (OSError, json.JSONDecodeError):
            public_metadata = None
    summary = {
        "source": args.input,
        "collected_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "local_video": str(video),
        "duration_sec": duration,
        "requested_frames": args.frames,
        "extracted_frames": len(list(frames_dir.glob("frame_*.jpg"))),
        "hook_frames": len(list(hook_dir.glob("hook_*.jpg"))),
        "analysis_audio": str(audio) if audio else None,
        "sidecar_files": sidecars,
        "public_metadata": public_metadata,
        "ffprobe": metadata,
        "rights_note": "Analysis only; do not reuse reference frames, audio, or captions in the final video without permission.",
    }
    (output / "metadata.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    if args.transcribe:
        if not audio:
            raise SystemExit("The video has no extractable audio for transcription")
        whisper = require("whisper")
        run([
            whisper, str(audio), "--output_dir", str(output), "--output_format", "all",
        ])
    print(f"Analysis pack: {output}")
    print(f"Frames: {summary['extracted_frames']} | Duration: {duration:.2f}s")


if __name__ == "__main__":
    main()
