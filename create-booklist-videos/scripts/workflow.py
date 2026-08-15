#!/usr/bin/env python3
"""Create and manage a recoverable book-video project with four approval gates."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = 1
GATES = ("research", "script", "storyboard", "production")
MANUAL_CHECKS = (
    "first_frame_hook", "subtitles_mobile_safe", "visual_continuity",
    "facts_and_quotes", "pronunciation_and_audio", "rights_and_licenses",
    "publish_copy_truthful",
)
PLACEHOLDERS = ("[待填写]", "TODO", "TBD")


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SystemExit(f"Missing project state: {path}") from exc
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path}: {exc}") from exc


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def gate_artifact_paths(project: Path, gate: str) -> list[Path]:
    relative = {
        "research": ("research/source_pack.md", "research/viral_dna.md"),
        "script": ("script/script.md", "script/script.csv"),
        "storyboard": (
            "storyboard/style_bible.md", "storyboard/storyboard.csv", "storyboard/prompts.csv",
        ),
        "production": (
            "release/booklist_video.mp4", "release/booklist_video.srt", "release/qc.json",
            "release/manual_qc.json", "release/release_copy.md", "production/asset_manifest.csv",
        ),
    }
    return [project / value for value in relative[gate]]


def gate_fingerprint(project: Path, gate: str) -> str | None:
    paths = gate_artifact_paths(project, gate)
    if any(not path.is_file() for path in paths):
        return None
    digest = hashlib.sha256()
    for path in paths:
        digest.update(str(path.relative_to(project)).encode("utf-8"))
        digest.update(b"\0")
        digest.update(sha256(path).encode("ascii"))
        digest.update(b"\0")
    return digest.hexdigest()


def approval_is_current(project: Path, state: dict, gate: str) -> bool:
    approval = state["approvals"][gate]
    return bool(
        approval.get("approved")
        and approval.get("fingerprint")
        and approval.get("fingerprint") == gate_fingerprint(project, gate)
    )


def write_if_missing(path: Path, content: str) -> None:
    if not path.exists():
        path.write_text(content, encoding="utf-8")


def has_real_content(path: Path, minimum: int = 40) -> tuple[bool, str]:
    if not path.is_file():
        return False, f"missing {path}"
    text = path.read_text(encoding="utf-8").strip()
    if len(text) < minimum:
        return False, f"{path} is too short"
    if any(marker in text for marker in PLACEHOLDERS):
        return False, f"{path} still contains a placeholder"
    return True, "ok"


def read_csv_rows(path: Path, required: set[str]) -> tuple[list[dict[str, str]], list[str]]:
    errors: list[str] = []
    if not path.is_file():
        return [], [f"missing {path}"]
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = set(reader.fieldnames or [])
        missing = sorted(required - fields)
        if missing:
            errors.append(f"{path} missing columns: {', '.join(missing)}")
        rows = list(reader)
    if not rows:
        errors.append(f"{path} has no data rows")
    return rows, errors


def validate_gate(project: Path, state: dict, gate: str) -> list[str]:
    errors: list[str] = []
    if gate == "research":
        for rel in ("research/source_pack.md", "research/viral_dna.md"):
            ok, reason = has_real_content(project / rel, 80)
            if not ok:
                errors.append(reason)

    elif gate == "script":
        ok, reason = has_real_content(project / "script/script.md", 80)
        if not ok:
            errors.append(reason)
        required = {"segment_id", "narration", "visual_goal", "fact_source", "risk_note"}
        rows, csv_errors = read_csv_rows(project / "script/script.csv", required)
        errors.extend(csv_errors)
        ids: set[str] = set()
        for number, row in enumerate(rows, 2):
            segment_id = (row.get("segment_id") or "").strip()
            narration = (row.get("narration") or "").strip()
            if not segment_id or not narration:
                errors.append(f"script.csv row {number}: segment_id and narration are required")
            if segment_id in ids:
                errors.append(f"script.csv row {number}: duplicate segment_id {segment_id}")
            ids.add(segment_id)

    elif gate == "storyboard":
        ok, reason = has_real_content(project / "storyboard/style_bible.md", 80)
        if not ok:
            errors.append(reason)
        required = {
            "shot_id", "segment_id", "duration_sec", "narration", "image_file",
            "prompt", "motion", "transition", "sound_cue",
        }
        rows, csv_errors = read_csv_rows(project / "storyboard/storyboard.csv", required)
        errors.extend(csv_errors)
        script_rows, script_errors = read_csv_rows(
            project / "script/script.csv",
            {"segment_id", "narration", "visual_goal", "fact_source", "risk_note"},
        )
        errors.extend(script_errors)
        valid_segments = {(row.get("segment_id") or "").strip() for row in script_rows}
        shot_ids: set[str] = set()
        duration = 0.0
        allowed_motion = {"static", "zoom_in", "zoom_out", "pan_left", "pan_right"}
        for number, row in enumerate(rows, 2):
            shot_id = (row.get("shot_id") or "").strip()
            prompt = (row.get("prompt") or "").strip()
            try:
                seconds = float(row.get("duration_sec") or 0)
                if seconds <= 0 or not math.isfinite(seconds):
                    raise ValueError
                duration += seconds
            except ValueError:
                errors.append(f"storyboard.csv row {number}: duration_sec must be positive")
            segment_id = (row.get("segment_id") or "").strip()
            narration = (row.get("narration") or "").strip()
            image_file = (row.get("image_file") or "").strip()
            if not shot_id or not prompt or not narration or not image_file or any(x in prompt for x in PLACEHOLDERS):
                errors.append(
                    f"storyboard.csv row {number}: shot_id, narration, image_file, and finished prompt are required"
                )
            if segment_id not in valid_segments:
                errors.append(f"storyboard.csv row {number}: unknown segment_id {segment_id}")
            if shot_id in shot_ids:
                errors.append(f"storyboard.csv row {number}: duplicate shot_id {shot_id}")
            shot_ids.add(shot_id)
            motion = (row.get("motion") or "static").strip()
            if motion not in allowed_motion:
                errors.append(f"storyboard.csv row {number}: unsupported motion {motion}")
            transition = (row.get("transition") or "cut").strip()
            if transition not in {"cut", "fade", "dissolve"}:
                errors.append(f"storyboard.csv row {number}: unsupported transition {transition}")
        target = float(state["target_duration_sec"])
        tolerance = max(2.0, target * 0.08)
        if rows and abs(duration - target) > tolerance:
            errors.append(
                f"storyboard duration {duration:.2f}s differs from target {target:.2f}s "
                f"by more than {tolerance:.2f}s"
            )
        prompt_required = {"shot_id", "prompt", "negative_prompt", "continuity_anchor"}
        prompt_rows, prompt_errors = read_csv_rows(project / "storyboard/prompts.csv", prompt_required)
        errors.extend(prompt_errors)
        prompt_ids = {(row.get("shot_id") or "").strip() for row in prompt_rows}
        for number, row in enumerate(prompt_rows, 2):
            for field in ("shot_id", "prompt", "negative_prompt", "continuity_anchor"):
                value = (row.get(field) or "").strip()
                if not value or any(marker in value for marker in PLACEHOLDERS):
                    errors.append(f"prompts.csv row {number}: {field} must be finished")
        missing_prompts = sorted(shot_ids - prompt_ids)
        if missing_prompts:
            errors.append(f"prompts.csv missing shot IDs: {', '.join(missing_prompts)}")

    elif gate == "production":
        video = project / "release/booklist_video.mp4"
        subtitle = project / "release/booklist_video.srt"
        qc_path = project / "release/qc.json"
        if not video.is_file() or video.stat().st_size < 10_000:
            errors.append(f"missing or implausibly small final video: {video}")
        if not subtitle.is_file() or subtitle.stat().st_size == 0:
            errors.append(f"missing subtitles: {subtitle}")
        if not qc_path.is_file():
            errors.append(f"missing QC report: {qc_path}")
        else:
            qc = read_json(qc_path)
            if not qc.get("pass"):
                errors.append(f"QC did not pass: {qc.get('errors', [])}")
            hashes = qc.get("input_hashes", {})
            checks = {
                "script": project / "script/script.md",
                "script_csv": project / "script/script.csv",
                "research_source_pack": project / "research/source_pack.md",
                "viral_dna": project / "research/viral_dna.md",
                "storyboard": project / "storyboard/storyboard.csv",
                "style_bible": project / "storyboard/style_bible.md",
                "prompts": project / "storyboard/prompts.csv",
                "srt": subtitle,
                "output": video,
            }
            audio_value = qc.get("narration_audio")
            if audio_value:
                checks["audio"] = Path(audio_value)
            else:
                errors.append("QC report does not identify the narration audio")
            music_value = qc.get("music_audio")
            if music_value:
                checks["music"] = Path(music_value)
            for label, path in checks.items():
                if not path.is_file():
                    errors.append(f"QC provenance input is missing: {path}")
                elif hashes.get(label) != sha256(path):
                    errors.append(f"QC is stale: {label} changed after render")
            for image_value, expected_hash in (hashes.get("images") or {}).items():
                image_path = Path(image_value)
                if not image_path.is_file():
                    errors.append(f"QC image input is missing: {image_path}")
                elif sha256(image_path) != expected_hash:
                    errors.append(f"QC is stale: image changed after render: {image_path}")
            target = float(state["target_duration_sec"])
            rendered = float(qc.get("duration_sec") or 0)
            tolerance = max(1.5, target * 0.03)
            if abs(rendered - target) > tolerance:
                errors.append(
                    f"final duration {rendered:.2f}s differs from target {target:.2f}s "
                    f"by more than {tolerance:.2f}s"
                )

        ok, reason = has_real_content(project / "release/release_copy.md", 80)
        if not ok:
            errors.append(reason)
        manual_path = project / "release/manual_qc.json"
        if not manual_path.is_file():
            errors.append(f"missing manual QC checklist: {manual_path}")
        else:
            manual = read_json(manual_path)
            failed = [name for name in MANUAL_CHECKS if manual.get(name) is not True]
            if failed:
                errors.append(f"manual QC is incomplete: {', '.join(failed)}")
            if len((manual.get("reviewer_note") or "").strip()) < 10:
                errors.append("manual QC reviewer_note must describe the review")
            if video.is_file() and manual.get("video_sha256") != sha256(video):
                errors.append("manual QC is stale: it was not completed for the current video")

        asset_required = {"asset_id", "type", "path", "source", "license", "status", "notes"}
        assets, asset_errors = read_csv_rows(project / "production/asset_manifest.csv", asset_required)
        errors.extend(asset_errors)
        manifest: dict[Path, dict[str, str]] = {}
        for row in assets:
            value = (row.get("path") or "").strip()
            if value:
                candidate = Path(value).expanduser()
                if not candidate.is_absolute():
                    candidate = project / candidate
                manifest[candidate.resolve()] = row
        used_assets: list[Path] = []
        storyboard_rows, _ = read_csv_rows(
            project / "storyboard/storyboard.csv",
            {"shot_id", "segment_id", "duration_sec", "narration", "image_file", "prompt", "motion", "transition", "sound_cue"},
        )
        for row in storyboard_rows:
            value = (row.get("image_file") or "").strip()
            if value:
                candidate = Path(value).expanduser()
                used_assets.append((candidate if candidate.is_absolute() else project / candidate).resolve())
        if qc_path.is_file():
            qc_for_assets = read_json(qc_path)
            for key in ("narration_audio", "music_audio"):
                if qc_for_assets.get(key):
                    used_assets.append(Path(qc_for_assets[key]).resolve())
        for asset in sorted(set(used_assets)):
            row = manifest.get(asset)
            if not row:
                errors.append(f"used asset is missing from manifest: {asset}")
                continue
            license_value = (row.get("license") or "").strip().casefold()
            if (row.get("status") or "").strip().casefold() != "approved":
                errors.append(f"asset is not approved in manifest: {asset}")
            if not license_value or license_value in {"unknown", "未知", "待确认", "tbd"}:
                errors.append(f"asset license is unresolved: {asset}")
    else:
        errors.append(f"unknown gate: {gate}")
    return errors


def first_unapproved(project: Path, state: dict) -> str:
    for gate in GATES:
        if not approval_is_current(project, state, gate):
            return gate
    return "complete"


def init_project(args: argparse.Namespace) -> None:
    project = args.project.resolve()
    state_path = project / "state.json"
    if state_path.exists():
        raise SystemExit(f"Project already exists: {state_path}")
    if not 15 <= args.duration <= 480:
        raise SystemExit("duration must be between 15 and 480 seconds")
    for rel in (
        "input", "research", "script", "storyboard", "production/images", "release"
    ):
        (project / rel).mkdir(parents=True, exist_ok=True)

    if bool(args.source_type) != bool(args.source):
        raise SystemExit("--source-type and --source must be provided together")
    books = list(args.book or [])
    references = list(args.reference or [])
    if args.source:
        if args.source_type == "book":
            books.append(args.source)
        else:
            references.append(args.source)
    if not books and not references:
        raise SystemExit("Provide --book, --reference, or the legacy --source-type/--source pair")
    source_type = "book" if books else "reference"
    source = books[0] if books else references[0]
    state = {
        "schema_version": SCHEMA_VERSION,
        "created_at": now_iso(),
        "updated_at": now_iso(),
        "source_type": source_type,
        "source": source,
        "inputs": {"books": books, "references": references},
        "target_duration_sec": args.duration,
        "aspect_ratio": args.aspect_ratio,
        "language": args.language,
        "mode": args.mode,
        "current_gate": "research",
        "approvals": {
            gate: {"approved": False, "approved_at": None, "note": "", "fingerprint": None}
            for gate in GATES
        },
        "history": [{"at": now_iso(), "event": "initialized", "gate": "research"}],
    }
    write_json(state_path, state)
    input_lines = ["# 输入", "", "## 书籍"]
    input_lines.extend(f"- {value}" for value in books)
    input_lines.extend(["", "## 参考视频"])
    input_lines.extend(f"- {value}" for value in references)
    write_if_missing(project / "input/source.md", "\n".join(input_lines) + "\n")
    write_if_missing(project / "research/source_pack.md", "# 书籍与事实包\n\n[待填写]\n")
    write_if_missing(project / "research/viral_dna.md", "# 爆款机制与原创角度\n\n[待填写]\n")
    write_if_missing(project / "script/script.md", "# 成片文案\n\n[待填写]\n")
    write_if_missing(
        project / "script/script.csv",
        "segment_id,narration,visual_goal,fact_source,risk_note\n"
        "S01,[待填写],[待填写],,\n",
    )
    write_if_missing(project / "storyboard/style_bible.md", "# 视觉圣经\n\n[待填写]\n")
    write_if_missing(
        project / "storyboard/storyboard.csv",
        "shot_id,segment_id,duration_sec,narration,image_file,prompt,motion,transition,sound_cue\n"
        "SH001,S01,5,[待填写],production/images/SH001.png,[待填写],static,cut,\n",
    )
    write_if_missing(
        project / "storyboard/prompts.csv",
        "shot_id,prompt,negative_prompt,continuity_anchor\n"
        "SH001,[待填写],[待填写],[待填写]\n",
    )
    write_if_missing(
        project / "production/asset_manifest.csv",
        "asset_id,type,path,source,license,status,notes\n",
    )
    write_if_missing(project / "release/release_copy.md", "# 发布包\n\n[待填写]\n")
    write_if_missing(
        project / "release/manual_qc.json",
        json.dumps({
            "first_frame_hook": False,
            "subtitles_mobile_safe": False,
            "visual_continuity": False,
            "facts_and_quotes": False,
            "pronunciation_and_audio": False,
            "rights_and_licenses": False,
            "publish_copy_truthful": False,
            "video_sha256": "",
            "reviewer_note": "",
        }, ensure_ascii=False, indent=2) + "\n",
    )
    print(f"Initialized: {project}")
    print("Current gate: research")


def load_project(project: Path) -> tuple[Path, dict]:
    root = project.resolve()
    state = read_json(root / "state.json")
    if state.get("schema_version") != SCHEMA_VERSION:
        raise SystemExit(f"Unsupported schema version: {state.get('schema_version')}")
    return root, state


def status_project(args: argparse.Namespace) -> None:
    project, state = load_project(args.project)
    print(f"Project: {project}")
    print(f"Source: {state['source_type']} — {state['source']}")
    print(f"Target: {state['target_duration_sec']}s {state['aspect_ratio']} {state['language']}")
    for gate in GATES:
        approval = state["approvals"][gate]
        current = approval_is_current(project, state, gate)
        mark = "✓" if current else ("!" if approval["approved"] else "·")
        validation = validate_gate(project, state, gate)
        readiness = "ready" if not validation else f"blocked ({len(validation)})"
        suffix = " stale approval" if approval["approved"] and not current else ""
        print(f"{mark} {gate:11} {readiness}{suffix}")
        if args.verbose and validation:
            for error in validation:
                print(f"    - {error}")
    print(f"Current gate: {first_unapproved(project, state)}")


def approve_gate(args: argparse.Namespace) -> None:
    project, state = load_project(args.project)
    gate = args.gate
    index = GATES.index(gate)
    upstream = [g for g in GATES[:index] if not approval_is_current(project, state, g)]
    if upstream:
        raise SystemExit(f"Approve upstream gates first: {', '.join(upstream)}")
    errors = validate_gate(project, state, gate)
    if errors:
        print(f"Cannot approve {gate}:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        raise SystemExit(2)
    state["approvals"][gate] = {
        "approved": True,
        "approved_at": now_iso(),
        "note": args.note or "",
        "fingerprint": gate_fingerprint(project, gate),
    }
    for downstream in GATES[index + 1:]:
        state["approvals"][downstream] = {
            "approved": False, "approved_at": None, "note": "", "fingerprint": None,
        }
    state["current_gate"] = first_unapproved(project, state)
    state["updated_at"] = now_iso()
    state["history"].append({"at": now_iso(), "event": "approved", "gate": gate, "note": args.note or ""})
    write_json(project / "state.json", state)
    print(f"Approved: {gate}")
    print(f"Current gate: {state['current_gate']}")


def invalidate_gate(args: argparse.Namespace) -> None:
    project, state = load_project(args.project)
    index = GATES.index(args.gate)
    for gate in GATES[index:]:
        state["approvals"][gate] = {
            "approved": False, "approved_at": None, "note": "", "fingerprint": None,
        }
    state["current_gate"] = args.gate
    state["updated_at"] = now_iso()
    state["history"].append({"at": now_iso(), "event": "invalidated", "gate": args.gate, "note": args.note or ""})
    write_json(project / "state.json", state)
    print(f"Invalidated {args.gate} and downstream gates; files were preserved.")


def record_manual_review(args: argparse.Namespace) -> None:
    project, state = load_project(args.project)
    video = project / "release/booklist_video.mp4"
    if not video.is_file():
        raise SystemExit("Render the final video before recording manual QC")
    if len(args.note.strip()) < 10:
        raise SystemExit("--note must briefly describe the completed review (at least 10 characters)")
    qc_path = project / "release/qc.json"
    if not qc_path.is_file() or not read_json(qc_path).get("pass"):
        raise SystemExit("Machine QC must pass before recording manual QC")
    path = project / "release/manual_qc.json"
    review = read_json(path) if path.is_file() else {name: False for name in MANUAL_CHECKS}
    selected = set(MANUAL_CHECKS if args.all_pass else (args.checks or []))
    if not selected:
        raise SystemExit("Provide --checks or --all-pass after actually reviewing the video")
    unknown = sorted(selected - set(MANUAL_CHECKS))
    if unknown:
        raise SystemExit(f"Unknown manual checks: {', '.join(unknown)}")
    for name in selected:
        review[name] = True
    review["video_sha256"] = sha256(video)
    review["reviewed_at"] = now_iso()
    review["reviewer_note"] = args.note
    write_json(path, review)
    remaining = [name for name in MANUAL_CHECKS if review.get(name) is not True]
    print(f"Recorded manual QC for {len(selected)} check(s).")
    print("Remaining: " + (", ".join(remaining) if remaining else "none"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="create a project")
    init.add_argument("project", type=Path)
    init.add_argument("--book", action="append", help="Book title/author; repeatable")
    init.add_argument("--reference", action="append", help="Reference video path/URL; repeatable")
    init.add_argument("--source-type", choices=("book", "reference"), help="Legacy single-input type")
    init.add_argument("--source", help="Legacy single-input value")
    init.add_argument("--duration", type=int, default=60)
    init.add_argument("--aspect-ratio", choices=("9:16", "16:9"), default="9:16")
    init.add_argument("--language", default="zh-CN")
    init.add_argument("--mode", choices=("manual", "assisted", "auto"), default="manual")
    init.set_defaults(func=init_project)

    status = sub.add_parser("status", help="show gate and artifact status")
    status.add_argument("project", type=Path)
    status.add_argument("--verbose", action="store_true")
    status.set_defaults(func=status_project)

    approve = sub.add_parser("approve", help="validate and approve a gate")
    approve.add_argument("project", type=Path)
    approve.add_argument("gate", choices=GATES)
    approve.add_argument("--note")
    approve.set_defaults(func=approve_gate)

    invalidate = sub.add_parser("invalidate", help="reopen a gate without deleting files")
    invalidate.add_argument("project", type=Path)
    invalidate.add_argument("gate", choices=GATES)
    invalidate.add_argument("--note")
    invalidate.set_defaults(func=invalidate_gate)

    review = sub.add_parser("review", help="record manual QC against the current final video")
    review.add_argument("project", type=Path)
    review.add_argument("--checks", nargs="*", choices=MANUAL_CHECKS)
    review.add_argument("--all-pass", action="store_true")
    review.add_argument("--note", required=True)
    review.set_defaults(func=record_manual_review)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
