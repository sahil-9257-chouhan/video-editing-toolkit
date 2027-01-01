"""Programmatic video assembler using MoviePy v2: merge clips, mix BGM, add title overlay."""

import argparse
import os
import sys
from typing import Tuple
from moviepy import (
    AudioFileClip,
    CompositeAudioClip,
    CompositeVideoClip,
    TextClip,
    VideoFileClip,
    concatenate_videoclips,
)


def parse_trim_range(spec: str) -> Tuple[float, float]:
    """Parse START:END seconds specification."""
    parts = spec.split(":", 1)
    if len(parts) != 2:
        raise ValueError(f"Invalid --trim format '{spec}'. Expected START:END (in seconds).")
    start, end = float(parts[0]), float(parts[1])
    if start < 0 or end <= start:
        raise ValueError(f"Invalid --trim bounds '{spec}': end must be > start >= 0.")
    return start, end


def mix_background_music(video_clip, bgm_path: str, bgm_volume: float):
    """Overlay background music at reduced volume onto video_clip's existing audio."""
    bgm = AudioFileClip(bgm_path).with_duration(video_clip.duration).with_volume_scaled(bgm_volume)
    if video_clip.audio is not None:
        mixed = CompositeAudioClip([video_clip.audio, bgm])
    else:
        mixed = bgm
    return video_clip.with_audio(mixed), bgm


def add_title_overlay(video_clip, title: str, font_path: str, font_size: int, duration: float):
    """Place a centered title overlay on top of video_clip for the opening seconds."""
    overlay_duration = min(duration, video_clip.duration)
    txt = (
        TextClip(
            text=title,
            font=font_path,
            font_size=font_size,
            color="white",
            stroke_color="black",
            stroke_width=2,
        )
        .with_duration(overlay_duration)
        .with_position("center")
    )
    return CompositeVideoClip([video_clip, txt])


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Merge clips, mix background music, and add a title overlay with MoviePy v2."
    )
    parser.add_argument("--clips", nargs="+", required=True, help="One or more input video clips.")
    parser.add_argument("--trim", help="Optional START:END trim in seconds applied to single/merged output.")
    parser.add_argument("--bgm", help="Optional background music audio file path.")
    parser.add_argument("--bgm-volume", type=float, default=0.18, help="BGM volume scale (default: 0.18).")
    parser.add_argument("--title", help="Optional opening title text overlay.")
    parser.add_argument(
        "--font",
        default="/System/Library/Fonts/Supplemental/Arial.ttf",
        help="Path to .ttf/.otf font file for title overlay.",
    )
    parser.add_argument("--font-size", type=int, default=64, help="Title font size (default: 64).")
    parser.add_argument("--title-duration", type=float, default=3.5, help="Title duration in seconds.")
    parser.add_argument("--fps", type=int, default=30, help="Output FPS (default: 30).")
    parser.add_argument("-o", "--output", default="final_edit.mp4", help="Output MP4 file path.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    for path in args.clips:
        if not os.path.exists(path):
            print(f"Error: Clip not found: {path}", file=sys.stderr)
            return 1

    if args.bgm and not os.path.exists(args.bgm):
        print(f"Error: BGM file not found: {args.bgm}", file=sys.stderr)
        return 1

    loaded_clips = []
    extra_resources = []
    try:
        loaded_clips = [VideoFileClip(p) for p in args.clips]
        final_clip = (
            loaded_clips[0]
            if len(loaded_clips) == 1
            else concatenate_videoclips(loaded_clips, method="compose")
        )

        if args.trim:
            start, end = parse_trim_range(args.trim)
            final_clip = final_clip.subclipped(start, min(end, final_clip.duration))

        if args.bgm:
            final_clip, bgm_clip = mix_background_music(final_clip, args.bgm, args.bgm_volume)
            extra_resources.append(bgm_clip)

        if args.title:
            if not os.path.exists(args.font):
                print(f"Error: Font file not found: {args.font}", file=sys.stderr)
                return 1
            final_clip = add_title_overlay(
                final_clip, args.title, args.font, args.font_size, args.title_duration
            )

        final_clip.write_videofile(
            args.output,
            fps=args.fps,
            codec="libx264",
            audio_codec="aac",
        )
        print(f"Exported video: {args.output}")
        return 0
    finally:
        for res in extra_resources:
            res.close()
        for clip in loaded_clips:
            clip.close()


if __name__ == "__main__":
    raise SystemExit(main())
