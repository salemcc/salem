#!/usr/bin/env python3
"""Render approved storyboard images and narration into a 9:16 or 16:9 book-video MP4."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from workflow import approval_is_current, validate_gate


WIDTH = 1080
HEIGHT = 1920
FPS = 30


def require(name: str) -> str:
    executable = shutil.which(name)
    if not executable:
        raise SystemExit(f"Required command is not installed: {name}")
    return executable


def run(command: list[str], label: str) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, text=True, capture_output=True)
    if result.returncode != 0:
        print(result.stdout, file=sys.stderr)
        print(result.stderr, file=sys.stderr)
        raise SystemExit(f"{label} failed with exit code {result.returncode}")
    return result


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def probe(ffprobe: str, path: Path) -> dict:
    result = run([
        ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path),
    ], f"ffprobe {path.name}")
    return json.loads(result.stdout)


def duration_from_probe(data: dict) -> float:
    try:
        return float(data["format"]["duration"])
    except (KeyError, TypeError, ValueError) as exc:
        raise SystemExit("Could not determine media duration") from exc


def resolve_asset(project: Path, value: str) -> Path:
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = project / candidate
    return candidate.resolve()


def load_storyboard(project: Path) -> list[dict]:
    path = project / "storyboard/storyboard.csv"
    if not path.is_file():
        raise SystemExit(f"Missing storyboard: {path}")
    required = {
        "shot_id", "segment_id", "duration_sec", "narration", "image_file",
        "prompt", "motion", "transition", "sound_cue",
    }
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = sorted(required - set(reader.fieldnames or []))
        if missing:
            raise SystemExit(f"Storyboard missing columns: {', '.join(missing)}")
        rows = list(reader)
    if not rows:
        raise SystemExit("Storyboard contains no shots")
    shots: list[dict] = []
    for number, row in enumerate(rows, 2):
        try:
            seconds = float(row["duration_sec"])
            if seconds <= 0 or not math.isfinite(seconds):
                raise ValueError
        except ValueError as exc:
            raise SystemExit(f"Storyboard row {number} has invalid duration_sec") from exc
        image = resolve_asset(project, row["image_file"].strip())
        if not image.is_file():
            raise SystemExit(f"Storyboard row {number} image does not exist: {image}")
        motion = (row.get("motion") or "static").strip()
        if motion not in {"static", "zoom_in", "zoom_out", "pan_left", "pan_right"}:
            raise SystemExit(f"Storyboard row {number} uses unsupported motion: {motion}")
        shots.append({**row, "duration": seconds, "image": image, "motion": motion})
    return shots


def motion_filter(motion: str, frames: int) -> str:
    base = f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,crop={WIDTH}:{HEIGHT}"
    if motion == "static":
        return f"{base},fps={FPS},format=yuv420p"
    if motion == "zoom_in":
        zoom = "min(zoom+0.0008,1.08)"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    elif motion == "zoom_out":
        zoom = "if(eq(on,0),1.08,max(1.001,zoom-0.0008))"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    elif motion == "pan_left":
        zoom = "1.08"
        x = f"(iw-iw/zoom)*(1-on/{max(1, frames - 1)})"
        y = "(ih-ih/zoom)/2"
    else:
        zoom = "1.08"
        x = f"(iw-iw/zoom)*on/{max(1, frames - 1)}"
        y = "(ih-ih/zoom)/2"
    return (
        f"{base},zoompan=z='{zoom}':x='{x}':y='{y}':"
        f"d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS},format=yuv420p"
    )


def srt_time(seconds: float) -> str:
    milliseconds = max(0, int(round(seconds * 1000)))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def split_caption(text: str, limit: int = 18) -> list[str]:
    compact = re.sub(r"\s+", " ", text).strip()
    if not compact:
        return []
    phrases = [part for part in re.split(r"(?<=[，。！？；：,.!?;:])", compact) if part]
    chunks: list[str] = []
    for phrase in phrases:
        while len(phrase) > limit:
            chunks.append(phrase[:limit])
            phrase = phrase[limit:]
        if phrase:
            if chunks and len(chunks[-1]) + len(phrase) <= limit:
                chunks[-1] += phrase
            else:
                chunks.append(phrase)
    wrapped: list[str] = []
    for chunk in chunks:
        if len(chunk) > 10:
            midpoint = len(chunk) // 2
            split_at = midpoint
            punctuation = [i + 1 for i, char in enumerate(chunk) if char in "，。！？；：,.!?;:"]
            nearby = [i for i in punctuation if 4 <= i <= len(chunk) - 4]
            if nearby:
                split_at = min(nearby, key=lambda value: abs(value - midpoint))
            wrapped.append(chunk[:split_at] + "\n" + chunk[split_at:])
        else:
            wrapped.append(chunk)
    return wrapped


def write_srt(path: Path, shots: list[dict]) -> None:
    blocks: list[str] = []
    start = 0.0
    index = 1
    for shot in shots:
        end = start + shot["render_duration"]
        captions = split_caption((shot.get("narration") or "").strip())
        weights = [max(1, len(caption.replace("\n", ""))) for caption in captions]
        caption_start = start
        for caption_index, caption in enumerate(captions):
            if caption_index == len(captions) - 1:
                caption_end = end
            else:
                caption_end = caption_start + shot["render_duration"] * weights[caption_index] / sum(weights)
            blocks.append(
                f"{index}\n{srt_time(caption_start)} --> {srt_time(caption_end)}\n{caption}\n"
            )
            index += 1
            caption_start = caption_end
        start = end
    if not blocks:
        raise SystemExit("Storyboard has no narration text; cannot create required subtitles")
    path.write_text("\n".join(blocks), encoding="utf-8")


def discover_cjk_font(requested: str | None) -> str:
    fc_list = shutil.which("fc-list")
    if not fc_list:
        raise SystemExit(
            "Cannot verify a Chinese font because fc-list is unavailable. Render without "
            "--burn-subtitles and deliver the generated SRT, or install fontconfig and a CJK font."
        )
    result = subprocess.run(
        [fc_list, ":lang=zh", "-f", "%{family}\n"], text=True, capture_output=True
    )
    families = []
    for line in result.stdout.splitlines():
        for family in line.split(","):
            family = family.strip()
            if family and family not in families:
                families.append(family)
    if not families:
        raise SystemExit(
            "No Chinese-capable font was found. Render without --burn-subtitles and deliver "
            "the generated SRT, or install a CJK font such as Noto Sans CJK SC."
        )
    if requested:
        matches = [family for family in families if requested.casefold() in family.casefold()]
        if not matches:
            raise SystemExit(
                f"Requested subtitle font '{requested}' is not available as a Chinese-capable font."
            )
        return matches[0]
    preferred = ("Noto Sans CJK SC", "Source Han Sans SC", "Microsoft YaHei", "PingFang SC")
    for name in preferred:
        for family in families:
            if name.casefold() in family.casefold():
                return family
    return families[0]


def subtitle_filter(path: Path, font: str) -> str:
    escaped = str(path).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    font_size = 13 if HEIGHT > WIDTH else 22
    margin_v = 150 if HEIGHT > WIDTH else 60
    style = (
        f"FontName={font},FontSize={font_size},PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H80000000,BorderStyle=1,Outline=2,Shadow=0,"
        f"Alignment=2,MarginV={margin_v},MarginL=80,MarginR=80"
    )
    return f"subtitles='{escaped}':force_style='{style}'"


def parse_rate(value: str) -> float:
    try:
        numerator, denominator = value.split("/", 1)
        return float(numerator) / float(denominator)
    except (ValueError, ZeroDivisionError):
        try:
            return float(value)
        except ValueError:
            return 0.0


def make_qc(
    ffprobe: str, output: Path, audio: Path, audio_duration: float,
    music: Path | None, project: Path, target_duration: float, shots: list[dict], srt: Path,
) -> dict:
    data = probe(ffprobe, output)
    video_streams = [s for s in data.get("streams", []) if s.get("codec_type") == "video"]
    audio_streams = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
    errors: list[str] = []
    video = video_streams[0] if video_streams else {}
    rendered_duration = duration_from_probe(data)
    width = video.get("width")
    height = video.get("height")
    fps = parse_rate(video.get("avg_frame_rate", "0/1"))
    if not video_streams:
        errors.append("missing video stream")
    if not audio_streams:
        errors.append("missing audio stream")
    if (width, height) != (WIDTH, HEIGHT):
        errors.append(f"resolution is {width}x{height}, expected {WIDTH}x{HEIGHT}")
    if abs(fps - FPS) > 0.5:
        errors.append(f"frame rate is {fps:.3f}, expected about {FPS}")
    if abs(rendered_duration - audio_duration) > 1.5:
        errors.append(
            f"video/audio duration difference is {abs(rendered_duration - audio_duration):.2f}s"
        )
    target_tolerance = max(1.5, target_duration * 0.03)
    if abs(rendered_duration - target_duration) > target_tolerance:
        errors.append(
            f"rendered duration {rendered_duration:.2f}s differs from target "
            f"{target_duration:.2f}s by more than {target_tolerance:.2f}s"
        )
    if video.get("codec_name") != "h264":
        errors.append(f"video codec is {video.get('codec_name')}, expected h264")
    if audio_streams and audio_streams[0].get("codec_name") != "aac":
        errors.append(f"audio codec is {audio_streams[0].get('codec_name')}, expected aac")
    return {
        "pass": not errors,
        "errors": errors,
        "output": str(output),
        "file_size_bytes": output.stat().st_size,
        "duration_sec": rendered_duration,
        "narration_duration_sec": audio_duration,
        "target_duration_sec": target_duration,
        "resolution": {"width": width, "height": height},
        "fps": fps,
        "video_codec": video.get("codec_name"),
        "audio_codec": audio_streams[0].get("codec_name") if audio_streams else None,
        "has_audio": bool(audio_streams),
        "shot_count": len(shots),
        "narration_audio": str(audio),
        "music_audio": str(music) if music else None,
        "input_hashes": {
            "script": sha256(project / "script/script.md"),
            "script_csv": sha256(project / "script/script.csv"),
            "research_source_pack": sha256(project / "research/source_pack.md"),
            "viral_dna": sha256(project / "research/viral_dna.md"),
            "storyboard": sha256(project / "storyboard/storyboard.csv"),
            "style_bible": sha256(project / "storyboard/style_bible.md"),
            "prompts": sha256(project / "storyboard/prompts.csv"),
            "audio": sha256(audio),
            "srt": sha256(srt),
            "output": sha256(output),
            "images": {str(shot["image"]): sha256(shot["image"]) for shot in shots},
        },
        "manual_checks_required": [
            "first-frame hook and mobile subtitle readability",
            "visual artifacts, identity continuity, and text corruption",
            "book facts, quotations, names, and pronunciation",
            "asset licenses and publish-copy claims",
        ],
    }


def main() -> None:
    global WIDTH, HEIGHT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--music", type=Path)
    parser.add_argument("--burn-subtitles", action="store_true")
    parser.add_argument("--subtitle-font", help="Chinese-capable font family for burned subtitles")
    parser.add_argument("--crf", type=int, default=20)
    parser.add_argument("--preset", default="medium")
    args = parser.parse_args()

    ffmpeg = require("ffmpeg")
    ffprobe = require("ffprobe")
    project = args.project.resolve()
    state_path = project / "state.json"
    if not state_path.is_file():
        raise SystemExit(f"Missing project state: {state_path}")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    aspect_ratio = state.get("aspect_ratio", "9:16")
    if aspect_ratio == "9:16":
        WIDTH, HEIGHT = 1080, 1920
    elif aspect_ratio == "16:9":
        WIDTH, HEIGHT = 1920, 1080
    else:
        raise SystemExit(f"Unsupported aspect ratio: {aspect_ratio}")
    if not approval_is_current(project, state, "storyboard"):
        raise SystemExit("Storyboard approval is missing or stale; approve it before rendering")
    storyboard_errors = validate_gate(project, state, "storyboard")
    if storyboard_errors:
        raise SystemExit("Storyboard is invalid: " + "; ".join(storyboard_errors))

    audio = resolve_asset(project, str(args.audio))
    if not audio.is_file():
        raise SystemExit(f"Narration audio does not exist: {audio}")
    music = resolve_asset(project, str(args.music)) if args.music else None
    if music and not music.is_file():
        raise SystemExit(f"Music file does not exist: {music}")
    output = project / "release/booklist_video.mp4"
    output.parent.mkdir(parents=True, exist_ok=True)
    srt = project / "release/booklist_video.srt"
    qc_path = project / "release/qc.json"

    shots = load_storyboard(project)
    audio_duration = duration_from_probe(probe(ffprobe, audio))
    storyboard_duration = sum(shot["duration"] for shot in shots)
    if storyboard_duration <= 0 or audio_duration <= 0:
        raise SystemExit("Storyboard and audio durations must be positive")
    scale = audio_duration / storyboard_duration
    for shot in shots:
        shot["render_duration"] = shot["duration"] * scale
    write_srt(srt, shots)
    cjk_font = discover_cjk_font(args.subtitle_font) if args.burn_subtitles else None
    cache_dir = project / "production/render_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="book-video-render-") as temp_dir_value:
        temp_dir = Path(temp_dir_value)
        clips: list[Path] = []
        for index, shot in enumerate(shots, 1):
            frames = max(1, int(math.ceil(shot["render_duration"] * FPS)))
            filter_value = motion_filter(shot["motion"], frames)
            cache_key = hashlib.sha256(
                (
                    sha256(shot["image"]) + f"|{shot['render_duration']:.6f}|{filter_value}|"
                    f"{args.preset}|{args.crf}"
                ).encode("utf-8")
            ).hexdigest()[:20]
            safe_shot_id = re.sub(r"[^A-Za-z0-9_-]", "_", shot["shot_id"])
            clip = cache_dir / f"{safe_shot_id}_{cache_key}.mp4"
            if not clip.is_file() or clip.stat().st_size < 1000:
                temp_clip = temp_dir / f"shot_{index:04d}.mp4"
                run([
                    ffmpeg, "-y", "-v", "error", "-loop", "1", "-i", str(shot["image"]),
                    "-vf", filter_value, "-t", f"{shot['render_duration']:.6f}",
                    "-an", "-r", str(FPS), "-c:v", "libx264", "-preset", args.preset,
                    "-crf", str(args.crf), "-pix_fmt", "yuv420p", str(temp_clip),
                ], f"render shot {shot['shot_id']}")
                temp_clip.replace(clip)
            clips.append(clip)

        concat_file = temp_dir / "concat.txt"
        concat_file.write_text(
            "".join(f"file '{clip.as_posix()}'\n" for clip in clips), encoding="utf-8"
        )
        assembled = temp_dir / "assembled.mp4"
        run([
            ffmpeg, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_file),
            "-c", "copy", str(assembled),
        ], "concatenate shots")

        command = [ffmpeg, "-y", "-v", "error", "-i", str(assembled), "-i", str(audio)]
        if music:
            command += ["-stream_loop", "-1", "-i", str(music)]
        if args.burn_subtitles:
            command += ["-vf", subtitle_filter(srt, cjk_font)]
        command += ["-map", "0:v:0"]
        if music:
            command += [
                "-filter_complex", "[1:a]volume=1.0[voice];[2:a]volume=0.14[bg];"
                "[voice][bg]amix=inputs=2:duration=first:dropout_transition=2[a]",
                "-map", "[a]",
            ]
        else:
            command += ["-map", "1:a:0"]
        temp_output = temp_dir / "final.mp4"
        command += [
            "-t", f"{audio_duration:.6f}", "-c:v", "libx264", "-preset", args.preset,
            "-crf", str(args.crf), "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(temp_output),
        ]
        run(command, "final mux")
        temp_output.replace(output)

    qc = make_qc(
        ffprobe, output, audio, audio_duration, music, project,
        float(state["target_duration_sec"]), shots, srt,
    )
    if music:
        qc["input_hashes"]["music"] = sha256(music)
    qc_path.write_text(json.dumps(qc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Video: {output}")
    print(f"Subtitles: {srt}")
    print(f"QC: {qc_path} — {'PASS' if qc['pass'] else 'FAIL'}")
    if not qc["pass"]:
        for error in qc["errors"]:
            print(f"- {error}", file=sys.stderr)
        raise SystemExit(3)


if __name__ == "__main__":
    main()
