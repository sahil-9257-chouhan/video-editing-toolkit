"""AI Video Generator for professional Long (16:9) and Shorts (9:16) videos.

Pipeline:
1. Generate or load a structured scene-by-scene storyboard (Gemini 2.5 Flash or JSON).
2. Synthesize neural voiceover + word/sentence timestamps per scene via edge-tts.
3. Produce scene visuals via Veo 3.1 video generation, Imagen 3 + Ken Burns zoom,
   Pexels HD stock B-roll, or kinetic typography cards (offline fallback).
4. Stitch scenes, mix background music, burn subtitles, and export H.264 MP4.
"""

import argparse
import asyncio
import json
import math
import os
import shutil
import subprocess
import sys
import textwrap
import time
from pathlib import Path
from typing import List, Optional, Tuple

import edge_tts
from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, Field


class Scene(BaseModel):
    """Single storyboard scene with narration and visual directions."""

    heading: str = Field(description="Short on-screen chapter or hook headline (3-6 words).")
    narration: str = Field(description="Spoken voiceover script for this scene.")
    visual_prompt: str = Field(description="Detailed cinematic prompt for AI image/video generation.")
    stock_query: str = Field(description="2-4 English keywords for stock B-roll search.")


class VideoScript(BaseModel):
    """Structured video storyboard returned by the LLM."""

    title: str = Field(description="Video title.")
    hook: str = Field(description="Opening 1-sentence hook.")
    scenes: List[Scene] = Field(description="Ordered list of video scenes.")


FORMAT_CONFIG = {
    "long": {"width": 1920, "height": 1080, "aspect": "16:9", "scene_range": "6 to 10", "font_size": 24, "margin_v": 42},
    "shorts": {"width": 1080, "height": 1920, "aspect": "9:16", "scene_range": "4 to 6", "font_size": 20, "margin_v": 140},
}

DEFAULT_VOICES = {
    "hi": "hi-IN-MadhurNeural",
    "en": "en-US-GuyNeural",
}


def require_ffmpeg() -> None:
    """Exit early if ffmpeg or ffprobe is unavailable."""
    for binary in ("ffmpeg", "ffprobe"):
        if not shutil.which(binary):
            raise RuntimeError(f"'{binary}' is not installed or not on PATH. Run ./setup_mac.sh first.")


def get_gemini_key() -> Optional[str]:
    """Return Gemini API key from supported environment variables."""
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")


def get_media_duration(path: Path) -> float:
    """Probe exact media duration in seconds using ffprobe."""
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return max(1.0, float(out))


def format_srt_ts(seconds: float) -> str:
    """Convert float seconds into SRT timestamp HH:MM:SS,mmm."""
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def escape_ffmpeg_path(path: Path) -> str:
    """Escape path characters for FFmpeg filter strings."""
    s = str(path.resolve())
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def generate_storyboard(topic: str, fmt: str, language: str) -> VideoScript:
    """Generate a structured Long or Shorts storyboard using Gemini 2.5 Flash."""
    api_key = get_gemini_key()
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY or GOOGLE_API_KEY is required for --topic generation. "
            "Export your key or pass --script-json instead."
        )

    from google import genai
    from google.genai import types

    cfg = FORMAT_CONFIG[fmt]
    lang_note = (
        "Write narration in natural conversational Hindi/Hinglish (Devanagari script is best for TTS)."
        if language == "hi"
        else "Write narration in crisp, engaging English."
    )
    style_note = (
        "High-retention YouTube Shorts / Reels script (40-55 seconds total). Start with a scroll-stopping hook."
        if fmt == "shorts"
        else "In-depth professional YouTube documentary/explainer (3-5 minutes total) with clear chapters and pacing."
    )

    prompt = (
        f"Create a professional video storyboard about: {topic}\n"
        f"Format: {fmt} ({cfg['aspect']}), with {cfg['scene_range']} scenes.\n"
        f"{style_note}\n{lang_note}\n"
        "Keep each visual_prompt cinematic and specific, and stock_query concise (2-4 English keywords)."
    )

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=VideoScript,
        ),
    )
    return response.parsed


async def synthesize_scene_audio(text: str, voice: str, mp3_path: Path) -> None:
    """Synthesize narration audio via edge-tts."""
    communicate = edge_tts.Communicate(text, voice)
    submaker = edge_tts.SubMaker()
    expected_boundary: Optional[str] = None

    with open(mp3_path, "wb") as audio_file:
        async for chunk in communicate.stream():
            chunk_type = chunk.get("type")
            if chunk_type == "audio":
                audio_file.write(chunk["data"])
            elif chunk_type in ("WordBoundary", "SentenceBoundary"):
                # edge-tts v7+ enforces a single boundary type per SubMaker instance.
                if expected_boundary is None:
                    expected_boundary = chunk_type
                if chunk_type == expected_boundary:
                    submaker.feed(chunk)


def render_kinetic_card(heading: str, scene_idx: int, width: int, height: int, img_path: Path) -> None:
    """Render a high-contrast gradient scene card as an offline/fallback visual."""
    palettes = [
        ((17, 17, 27), (36, 39, 58), (203, 166, 247)),
        ((15, 23, 42), (30, 58, 138), (56, 189, 248)),
        ((24, 24, 27), (63, 63, 70), (250, 204, 21)),
        ((17, 24, 39), (6, 78, 59), (52, 211, 153)),
    ]
    top_rgb, bot_rgb, accent = palettes[scene_idx % len(palettes)]

    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)
    for y in range(height):
        ratio = y / max(1, height - 1)
        color = tuple(int(top_rgb[i] * (1 - ratio) + bot_rgb[i] * ratio) for i in range(3))
        draw.line([(0, y), (width, y)], fill=color)

    font_candidates = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    font_size = 76 if height > width else 84
    font = ImageFont.load_default()
    for fpath in font_candidates:
        if os.path.exists(fpath):
            font = ImageFont.truetype(fpath, font_size)
            break

    wrapped = textwrap.fill(heading, width=18 if height > width else 28)
    bbox = draw.multiline_textbbox((0, 0), wrapped, font=font, align="center")
    text_w, text_h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (width - text_w) // 2
    ty = (height - text_h) // 2

    bar_w = 120
    draw.rounded_rectangle(
        [(width - bar_w) // 2, ty - 48, (width + bar_w) // 2, ty - 38],
        radius=5,
        fill=accent,
    )
    draw.multiline_text((tx, ty), wrapped, font=font, fill=(255, 255, 255), align="center")
    img.save(img_path, format="PNG")


def generate_imagen_image(prompt: str, aspect: str, img_path: Path) -> bool:
    """Generate a scene image using Imagen 3 via google-genai."""
    api_key = get_gemini_key()
    if not api_key:
        return False

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    result = client.models.generate_images(
        model="imagen-3.0-generate-002",
        prompt=prompt,
        config=types.GenerateImagesConfig(
            number_of_images=1,
            output_mime_type="image/png",
            aspect_ratio=aspect,
        ),
    )
    if not result.generated_images:
        return False
    result.generated_images[0].image.save(str(img_path))
    return True


def generate_veo_clip(prompt: str, aspect: str, clip_path: Path) -> bool:
    """Generate an AI video clip using Veo 3.1 via google-genai."""
    api_key = get_gemini_key()
    if not api_key:
        return False

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    operation = client.models.generate_videos(
        model="veo-3.1-generate-preview",
        prompt=prompt,
        config=types.GenerateVideosConfig(aspect_ratio=aspect),
    )
    while not operation.done:
        time.sleep(10)
        operation = client.operations.get(operation)

    if not operation.response or not operation.response.generated_videos:
        return False

    video_ref = operation.response.generated_videos[0].video
    client.files.download(file=video_ref)
    video_ref.save(str(clip_path))
    return True


def download_pexels_clip(query: str, orientation: str, clip_path: Path) -> bool:
    """Fetch a matching HD stock video from Pexels API."""
    pexels_key = os.environ.get("PEXELS_API_KEY")
    if not pexels_key:
        return False

    import requests

    resp = requests.get(
        "https://api.pexels.com/videos/search",
        headers={"Authorization": pexels_key},
        params={"query": query, "orientation": orientation, "per_page": 3},
        timeout=30,
    )
    resp.raise_for_status()
    videos = resp.json().get("videos", [])
    if not videos:
        return False

    files = sorted(videos[0].get("video_files", []), key=lambda x: x.get("width", 0), reverse=True)
    hd_files = [f for f in files if f.get("file_type") == "video/mp4" and f.get("link")]
    if not hd_files:
        return False

    video_resp = requests.get(hd_files[0]["link"], stream=True, timeout=60)
    video_resp.raise_for_status()
    with open(clip_path, "wb") as f:
        for chunk in video_resp.iter_content(chunk_size=65536):
            f.write(chunk)
    return True


def fit_video_to_audio(
    raw_video: Path, audio_path: Path, out_clip: Path, width: int, height: int, duration: float
) -> None:
    """Loop/trim video to match audio duration and scale/crop to exact target resolution."""
    vf = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1"
    cmd = [
        "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(raw_video), "-i", str(audio_path),
        "-t", f"{duration:.3f}", "-vf", vf,
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-r", "30", "-shortest", str(out_clip),
    ]
    subprocess.run(cmd, check=True)


def animate_image_to_audio(
    img_path: Path, audio_path: Path, out_clip: Path, width: int, height: int, duration: float
) -> None:
    """Turn a static image into a smooth Ken Burns zoom clip synced to audio_path."""
    frames = max(30, int(math.ceil(duration * 30)))
    vf = (
        f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase,"
        f"crop={width * 2}:{height * 2},"
        f"zoompan=z='min(zoom+0.0007,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d={frames}:s={width}x{height}:fps=30,setsar=1"
    )
    cmd = [
        "ffmpeg", "-y", "-i", str(img_path), "-i", str(audio_path),
        "-t", f"{duration:.3f}", "-vf", vf,
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", str(out_clip),
    ]
    subprocess.run(cmd, check=True)


def build_scene_visual(
    scene: Scene,
    idx: int,
    visual_mode: str,
    fmt: str,
    work_dir: Path,
    audio_path: Path,
    duration: float,
) -> Path:
    """Create a finished, audio-synced MP4 clip for one scene using the selected visual backend."""
    cfg = FORMAT_CONFIG[fmt]
    width, height, aspect = cfg["width"], cfg["height"], cfg["aspect"]
    orientation = "portrait" if fmt == "shorts" else "landscape"
    out_clip = work_dir / f"scene_{idx:02d}.mp4"

    raw_vid = work_dir / f"raw_{idx:02d}.mp4"
    raw_img = work_dir / f"raw_{idx:02d}.png"

    if visual_mode == "veo":
        if generate_veo_clip(scene.visual_prompt, aspect, raw_vid):
            fit_video_to_audio(raw_vid, audio_path, out_clip, width, height, duration)
            return out_clip
        raise RuntimeError("Veo video generation failed. Verify GEMINI_API_KEY / billing access.")

    if visual_mode in ("imagen", "auto") and get_gemini_key():
        if generate_imagen_image(scene.visual_prompt, aspect, raw_img):
            animate_image_to_audio(raw_img, audio_path, out_clip, width, height, duration)
            return out_clip

    if visual_mode in ("pexels", "auto") and os.environ.get("PEXELS_API_KEY"):
        if download_pexels_clip(scene.stock_query, orientation, raw_vid):
            fit_video_to_audio(raw_vid, audio_path, out_clip, width, height, duration)
            return out_clip

    if visual_mode == "pexels" and not os.environ.get("PEXELS_API_KEY"):
        raise RuntimeError("PEXELS_API_KEY is required when --visual-mode pexels is chosen.")
    if visual_mode == "imagen" and not get_gemini_key():
        raise RuntimeError("GEMINI_API_KEY is required when --visual-mode imagen is chosen.")

    render_kinetic_card(scene.heading, idx, width, height, raw_img)
    animate_image_to_audio(raw_img, audio_path, out_clip, width, height, duration)
    return out_clip


def split_caption_chunks(
    text: str, start_s: float, end_s: float, max_words: int
) -> List[Tuple[float, float, str]]:
    """Split narration into short, readable subtitle cues timed proportionally by word count."""
    words = text.split()
    if not words:
        return []
    chunks = [" ".join(words[i : i + max_words]) for i in range(0, len(words), max_words)]
    total_chars = max(1, sum(len(c) for c in chunks))
    total_dur = max(0.5, end_s - start_s)

    timed: List[Tuple[float, float, str]] = []
    cursor = start_s
    for chunk in chunks:
        slice_dur = total_dur * (len(chunk) / total_chars)
        timed.append((cursor, cursor + slice_dur, chunk))
        cursor += slice_dur
    return timed


def write_timeline_srt(timings: List[Tuple[float, float, str]], fmt: str, srt_path: Path) -> None:
    """Write paced, readable subtitles to an SRT file."""
    max_words = 6 if fmt == "shorts" else 10
    cues: List[Tuple[float, float, str]] = []
    for start_s, end_s, text in timings:
        cues.extend(split_caption_chunks(text.strip(), start_s, end_s, max_words))

    with open(srt_path, "w", encoding="utf-8") as f:
        for idx, (s, e, chunk_text) in enumerate(cues, start=1):
            f.write(f"{idx}\n{format_srt_ts(s)} --> {format_srt_ts(e)}\n{chunk_text}\n\n")


def assemble_final_video(
    scene_clips: List[Path],
    srt_path: Path,
    output_path: Path,
    fmt: str,
    bgm_path: Optional[Path],
    bgm_volume: float,
    work_dir: Path,
) -> None:
    """Concatenate scenes, optionally mix BGM, burn subtitles, and export final MP4."""
    concat_txt = work_dir / "concat.txt"
    with open(concat_txt, "w", encoding="utf-8") as f:
        for clip in scene_clips:
            escaped = str(clip.resolve()).replace("'", "'\\''")
            f.write(f"file '{escaped}'\n")

    merged = work_dir / "merged_raw.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(merged)],
        check=True,
    )

    cfg = FORMAT_CONFIG[fmt]
    esc_srt = escape_ffmpeg_path(srt_path)
    style = (
        f"Fontsize={cfg['font_size']},PrimaryColour=&H00FFFFFF,"
        f"OutlineColour=&H00000000,Outline=2,Alignment=2,MarginV={cfg['margin_v']}"
    )
    sub_vf = f"subtitles='{esc_srt}':force_style='{style}'"

    if bgm_path:
        cmd = [
            "ffmpeg", "-y", "-i", str(merged), "-stream_loop", "-1", "-i", str(bgm_path),
            "-filter_complex",
            f"[1:a]volume={bgm_volume}[bgm];[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-vf", sub_vf,
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(output_path),
        ]
    else:
        cmd = [
            "ffmpeg", "-y", "-i", str(merged), "-vf", sub_vf,
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-movflags", "+faststart", str(output_path),
        ]
    subprocess.run(cmd, check=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create professional AI Long (16:9) and Shorts (9:16) videos.")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--topic", help="Topic/prompt for Gemini 2.5 Flash to generate storyboard.")
    src.add_argument("--script-json", help="Path to an existing JSON storyboard file.")
    parser.add_argument("--format", dest="fmt", choices=["long", "shorts"], default="shorts")
    parser.add_argument("--language", choices=["hi", "en"], default="hi")
    parser.add_argument("--voice", help="Optional edge-tts voice override (e.g. hi-IN-SwaraNeural).")
    parser.add_argument(
        "--visual-mode",
        choices=["auto", "veo", "imagen", "pexels", "cards"],
        default="auto",
        help="Visual source: auto (Imagen -> Pexels -> kinetic cards), veo, imagen, pexels, or cards.",
    )
    parser.add_argument("--bgm", help="Optional background music audio path.")
    parser.add_argument("--bgm-volume", type=float, default=0.12)
    parser.add_argument("--work-dir", default="ai_output", help="Working directory for intermediate assets.")
    parser.add_argument("-o", "--output", help="Final output MP4 file path.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    require_ffmpeg()

    work_dir = Path(args.work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    if args.script_json:
        with open(args.script_json, "r", encoding="utf-8") as f:
            script = VideoScript.model_validate(json.load(f))
    else:
        print(f"Generating {args.fmt} storyboard via Gemini 2.5 Flash...")
        script = generate_storyboard(args.topic, args.fmt, args.language)
        saved_script = work_dir / f"storyboard_{args.fmt}.json"
        saved_script.write_text(script.model_dump_json(indent=2), encoding="utf-8")
        print(f"Saved storyboard JSON: {saved_script}")

    voice = args.voice or DEFAULT_VOICES[args.language]
    bgm_path = Path(args.bgm) if args.bgm else None
    if bgm_path and not bgm_path.exists():
        print(f"Error: BGM file not found: {bgm_path}", file=sys.stderr)
        return 1

    scene_clips: List[Path] = []
    timings: List[Tuple[float, float, str]] = []
    cursor = 0.0

    for idx, scene in enumerate(script.scenes, start=1):
        print(f"[{idx}/{len(script.scenes)}] Synthesizing voiceover: {scene.heading}")
        mp3_path = work_dir / f"voice_{idx:02d}.mp3"
        asyncio.run(synthesize_scene_audio(scene.narration, voice, mp3_path))
        dur = get_media_duration(mp3_path)
        timings.append((cursor, cursor + dur, scene.narration))
        cursor += dur

        print(f"[{idx}/{len(script.scenes)}] Generating visual ({args.visual_mode}, {dur:.1f}s)...")
        clip = build_scene_visual(scene, idx, args.visual_mode, args.fmt, work_dir, mp3_path, dur)
        scene_clips.append(clip)

    srt_path = work_dir / f"captions_{args.fmt}.srt"
    write_timeline_srt(timings, args.fmt, srt_path)

    output_path = Path(args.output) if args.output else work_dir / f"ai_{args.fmt}_final.mp4"
    print(f"Assembling final {args.fmt} video -> {output_path}")
    assemble_final_video(scene_clips, srt_path, output_path, args.fmt, bgm_path, args.bgm_volume, work_dir)
    print(f"Done! Final AI video saved at: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
