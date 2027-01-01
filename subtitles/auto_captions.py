"""Generate .srt captions from video/audio via faster-whisper and optionally burn them in."""

import argparse
import os
import shutil
import subprocess
import sys
from typing import Optional
from faster_whisper import WhisperModel


def format_srt_timestamp(seconds: float) -> str:
    """Convert float seconds into SRT timestamp format HH:MM:SS,mmm."""
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def escape_ffmpeg_path(path: str) -> str:
    """Escape special filter characters so FFmpeg subtitles filter accepts arbitrary paths."""
    return path.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def generate_srt(
    media_path: str,
    srt_path: str,
    model_size: str = "small",
    language: Optional[str] = None,
    device: str = "cpu",
    compute_type: str = "int8",
) -> None:
    """Transcribe media_path and write an SRT file to srt_path."""
    model = WhisperModel(model_size, device=device, compute_type=compute_type)
    segments, info = model.transcribe(
        media_path,
        language=language,
        beam_size=5,
        vad_filter=True,
    )
    print(f"Detected language: {info.language} (prob={info.language_probability:.2f})")

    with open(srt_path, "w", encoding="utf-8") as f:
        for idx, seg in enumerate(segments, start=1):
            start_ts = format_srt_timestamp(seg.start)
            end_ts = format_srt_timestamp(seg.end)
            text = seg.text.strip()
            f.write(f"{idx}\n{start_ts} --> {end_ts}\n{text}\n\n")
            print(f"[{start_ts} --> {end_ts}] {text}")


def burn_subtitles(video_path: str, srt_path: str, output_path: str) -> None:
    """Hardcode SRT subtitles onto video_path using FFmpeg."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is not installed or not on PATH.")

    escaped = escape_ffmpeg_path(os.path.abspath(srt_path))
    style = "Fontsize=24,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2"
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        video_path,
        "-vf",
        f"subtitles='{escaped}':force_style='{style}'",
        "-c:v",
        "libx264",
        "-crf",
        "20",
        "-c:a",
        "copy",
        output_path,
    ]
    subprocess.run(cmd, check=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate AI subtitles (.srt) using faster-whisper and optionally burn into video."
    )
    parser.add_argument("input", help="Path to input video or audio file.")
    parser.add_argument("-o", "--output", help="Output .srt file path.")
    parser.add_argument(
        "--model",
        default="small",
        help="Whisper model size: tiny, base, small, medium, large-v3 (default: small).",
    )
    parser.add_argument(
        "--language",
        default=None,
        help="Optional ISO language code (e.g., hi, en). Auto-detected if omitted.",
    )
    parser.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    parser.add_argument("--compute-type", default="int8")
    parser.add_argument(
        "--burn",
        action="store_true",
        help="Burn generated subtitles into a new MP4 video using FFmpeg.",
    )
    parser.add_argument("--burn-output", help="Output path for burned video.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not os.path.exists(args.input):
        print(f"Error: Input file not found: {args.input}", file=sys.stderr)
        return 1

    base = os.path.splitext(args.input)[0]
    srt_path = args.output or f"{base}.srt"

    generate_srt(
        media_path=args.input,
        srt_path=srt_path,
        model_size=args.model,
        language=args.language,
        device=args.device,
        compute_type=args.compute_type,
    )
    print(f"Saved subtitles: {srt_path}")

    if args.burn:
        burned_path = args.burn_output or f"{base}_subtitled.mp4"
        burn_subtitles(args.input, srt_path, burned_path)
        print(f"Saved subtitled video: {burned_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
