"""Extract multiple viral 9:16 AI Shorts from a long-form video.

Pipeline:
1. Transcribe the long video with timestamp accuracy via faster-whisper.
2. Identify high-retention 25-58s clips via Gemini 2.5 Flash (or --manual-clips).
3. Cut, center-crop to 1080x1920 (9:16), and burn segment-synced subtitles.
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from faster_whisper import WhisperModel
from pydantic import BaseModel, Field


class ViralMoment(BaseModel):
    """Single highlight segment selected from a long video."""

    start_sec: float = Field(description="Clip start timestamp in seconds.")
    end_sec: float = Field(description="Clip end timestamp in seconds (25-58s after start_sec).")
    hook_title: str = Field(description="Short catchy Shorts title.")
    reason: str = Field(description="Why this segment works as a viral Short.")


class ShortsPlan(BaseModel):
    """Collection of viral Shorts segments."""

    clips: List[ViralMoment]


def format_srt_ts(seconds: float) -> str:
    """Convert float seconds into SRT timestamp HH:MM:SS,mmm."""
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def escape_ffmpeg_path(path: Path) -> str:
    """Escape special filter characters for FFmpeg subtitles filter."""
    s = str(path.resolve())
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def transcribe_segments(video_path: Path, model_size: str, language: Optional[str]) -> list:
    """Transcribe video_path and return list of (start, end, text) tuples."""
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, info = model.transcribe(str(video_path), language=language, beam_size=5, vad_filter=True)
    print(f"Detected language: {info.language} (prob={info.language_probability:.2f})")
    return [(seg.start, seg.end, seg.text.strip()) for seg in segments]


def pick_viral_clips_with_ai(transcript: list, max_clips: int) -> List[ViralMoment]:
    """Use Gemini 2.5 Flash to pick the strongest standalone Shorts moments."""
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY or GOOGLE_API_KEY is needed for AI highlight selection. "
            "Set your key or pass --manual-clips START:END,START:END."
        )

    from google import genai
    from google.genai import types

    formatted = "\n".join(f"[{s:.1f}s - {e:.1f}s] {t}" for s, e, t in transcript)
    prompt = (
        f"From this video transcript, select up to {max_clips} standalone high-retention Shorts clips.\n"
        "Each clip MUST be between 25 and 58 seconds long, start on a strong hook, and end on a complete thought.\n\n"
        f"{formatted}"
    )

    client = genai.Client(api_key=api_key)
    resp = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ShortsPlan,
        ),
    )
    return resp.parsed.clips[:max_clips]


def parse_manual_clips(spec: str) -> List[ViralMoment]:
    """Parse START:END,START:END string into ViralMoment objects."""
    moments = []
    for idx, part in enumerate(spec.split(","), start=1):
        start_s, end_s = part.strip().split(":", 1)
        start, end = float(start_s), float(end_s)
        if end <= start:
            raise ValueError(f"Invalid clip bounds '{part}': end must exceed start.")
        moments.append(
            ViralMoment(start_sec=start, end_sec=end, hook_title=f"Short {idx}", reason="Manual range")
        )
    return moments


def write_clip_srt(transcript: list, clip_start: float, clip_end: float, srt_path: Path) -> bool:
    """Write relative-timestamped SRT lines overlapping [clip_start, clip_end]."""
    lines = []
    for seg_start, seg_end, text in transcript:
        if seg_end <= clip_start or seg_start >= clip_end or not text:
            continue
        rel_start = max(0.0, seg_start - clip_start)
        rel_end = min(clip_end - clip_start, seg_end - clip_start)
        if rel_end > rel_start:
            lines.append((rel_start, rel_end, text))

    with open(srt_path, "w", encoding="utf-8") as f:
        for idx, (s, e, txt) in enumerate(lines, start=1):
            f.write(f"{idx}\n{format_srt_ts(s)} --> {format_srt_ts(e)}\n{txt}\n\n")
    return bool(lines)


def render_vertical_short(
    source_video: Path, moment: ViralMoment, srt_path: Optional[Path], out_mp4: Path
) -> None:
    """Cut, crop to 1080x1920 (9:16), and optionally burn captions."""
    duration = moment.end_sec - moment.start_sec
    vf_parts = ["scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920"]
    if srt_path and srt_path.exists():
        esc = escape_ffmpeg_path(srt_path)
        style = "Fontsize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,Alignment=2,MarginV=140"
        vf_parts.append(f"subtitles='{esc}':force_style='{style}'")

    cmd = [
        "ffmpeg", "-y", "-ss", f"{moment.start_sec:.2f}", "-i", str(source_video),
        "-t", f"{duration:.2f}", "-vf", ",".join(vf_parts),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_mp4),
    ]
    subprocess.run(cmd, check=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Turn a long video into multiple captioned 9:16 AI Shorts.")
    parser.add_argument("input", help="Path to source long video.")
    parser.add_argument("--clips", type=int, default=3, help="Max AI Shorts to extract (default: 3).")
    parser.add_argument("--manual-clips", help="Optional START:END,START:END in seconds (skips Gemini).")
    parser.add_argument("--model", default="small", help="Whisper model size (default: small).")
    parser.add_argument("--language", default=None, help="Optional language code (e.g. hi, en).")
    parser.add_argument("--out-dir", default="ai_shorts_out", help="Output directory for generated Shorts.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not shutil.which("ffmpeg"):
        print("Error: ffmpeg is not installed or not on PATH.", file=sys.stderr)
        return 1

    src = Path(args.input)
    if not src.exists():
        print(f"Error: Input file not found: {src}", file=sys.stderr)
        return 1

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    print("Transcribing long video with faster-whisper...")
    transcript = transcribe_segments(src, args.model, args.language)

    if args.manual_clips:
        moments = parse_manual_clips(args.manual_clips)
    else:
        print("Selecting viral moments with Gemini 2.5 Flash...")
        moments = pick_viral_clips_with_ai(transcript, args.clips)

    for idx, moment in enumerate(moments, start=1):
        srt_path = out_dir / f"short_{idx:02d}.srt"
        has_subs = write_clip_srt(transcript, moment.start_sec, moment.end_sec, srt_path)
        out_mp4 = out_dir / f"short_{idx:02d}.mp4"
        print(
            f"[{idx}/{len(moments)}] Rendering '{moment.hook_title}' "
            f"({moment.start_sec:.1f}s - {moment.end_sec:.1f}s) -> {out_mp4}"
        )
        render_vertical_short(src, moment, srt_path if has_subs else None, out_mp4)

    print(f"All Shorts saved in: {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
