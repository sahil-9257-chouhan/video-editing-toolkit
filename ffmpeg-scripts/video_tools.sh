#!/bin/bash
# Unified FFmpeg & Auto-Editor CLI helper for common video editing tasks.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  video_tools.sh trim <input> <start> <end> [output]
  video_tools.sh merge <output> <input1> <input2> [more_inputs...]
  video_tools.sh compress <input> [crf=24] [output]
  video_tools.sh reels <input> [output]
  video_tools.sh silence-cut <input> [margin=0.2s] [threshold=0.04] [output]
  video_tools.sh export-nle <input> <resolve|premiere|final-cut-pro> [output]
  video_tools.sh burn-subs <input> <srt_file> [output]
  video_tools.sh extract-audio <input> [output]
EOF
}

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Error: '$1' is not installed or not on PATH. Run ./setup_mac.sh first." >&2
    exit 1
  fi
}

default_out() {
  local input="$1"
  local suffix="$2"
  local ext="${3:-mp4}"
  local base="${input%.*}"
  echo "${base}_${suffix}.${ext}"
}

escape_ffmpeg_filter_path() {
  local p="$1"
  p="${p//\\/\\\\}"
  p="${p//:/\\:}"
  p="${p//\'/\\\'}"
  echo "$p"
}

cmd_trim() {
  [ "$#" -ge 3 ] || { usage; exit 1; }
  require_cmd ffmpeg
  local input="$1"
  local start="$2"
  local end="$3"
  local output="${4:-$(default_out "$input" "trimmed")}"

  ffmpeg -y -ss "$start" -to "$end" -i "$input" -c copy "$output"
  echo "Created: $output"
}

cmd_merge() {
  [ "$#" -ge 3 ] || { usage; exit 1; }
  require_cmd ffmpeg
  local output="$1"
  shift

  local list_file
  list_file="$(mktemp /tmp/ffmpeg_concat_XXXXXX.txt)"
  trap 'rm -f "$list_file"' EXIT

  local clip abs_clip escaped
  for clip in "$@"; do
    abs_clip="$(cd "$(dirname "$clip")" && pwd)/$(basename "$clip")"
    escaped="${abs_clip//\'/\'\\\'\'}"
    printf "file '%s'\n" "$escaped" >> "$list_file"
  done

  ffmpeg -y -f concat -safe 0 -i "$list_file" -c copy "$output"
  echo "Merged into: $output"
}

cmd_compress() {
  [ "$#" -ge 1 ] || { usage; exit 1; }
  require_cmd ffmpeg
  local input="$1"
  local crf="${2:-24}"
  local output="${3:-$(default_out "$input" "compressed")}"

  ffmpeg -y -i "$input" \
    -c:v libx264 -preset medium -crf "$crf" -pix_fmt yuv420p \
    -c:a aac -b:a 128k -movflags +faststart \
    "$output"
  echo "Compressed: $output"
}

cmd_reels() {
  [ "$#" -ge 1 ] || { usage; exit 1; }
  require_cmd ffmpeg
  local input="$1"
  local output="${2:-$(default_out "$input" "reels_9x16")}"

  # Scale to fill 1080x1920 and center-crop to exact 9:16 portrait dimensions.
  ffmpeg -y -i "$input" \
    -vf "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920" \
    -c:v libx264 -preset medium -crf 20 -pix_fmt yuv420p \
    -c:a aac -b:a 192k -movflags +faststart \
    "$output"
  echo "Created 9:16 Reels video: $output"
}

cmd_silence_cut() {
  [ "$#" -ge 1 ] || { usage; exit 1; }
  require_cmd auto-editor
  local input="$1"
  local margin="${2:-0.2s}"
  local threshold="${3:-0.04}"
  local output="${4:-$(default_out "$input" "nocut")}"

  auto-editor "$input" \
    --margin "$margin" \
    --edit "audio:threshold=$threshold" \
    -o "$output"
  echo "Silence-cut video saved: $output"
}

cmd_export_nle() {
  [ "$#" -ge 2 ] || { usage; exit 1; }
  require_cmd auto-editor
  local input="$1"
  local target="$2"
  local output="${3:-}"

  case "$target" in
    resolve|premiere|final-cut-pro) ;;
    *)
      echo "Error: target must be 'resolve', 'premiere', or 'final-cut-pro'." >&2
      exit 1
      ;;
  esac

  if [ -n "$output" ]; then
    auto-editor "$input" --export "$target" -o "$output"
  else
    auto-editor "$input" --export "$target"
  fi
}

cmd_burn_subs() {
  [ "$#" -ge 2 ] || { usage; exit 1; }
  require_cmd ffmpeg
  local input="$1"
  local srt="$2"
  local output="${3:-$(default_out "$input" "subtitled")}"
  local esc_srt
  esc_srt="$(escape_ffmpeg_filter_path "$srt")"

  ffmpeg -y -i "$input" \
    -vf "subtitles='${esc_srt}':force_style='Fontsize=24,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2'" \
    -c:v libx264 -crf 20 -c:a copy \
    "$output"
  echo "Subtitled video saved: $output"
}

cmd_extract_audio() {
  [ "$#" -ge 1 ] || { usage; exit 1; }
  require_cmd ffmpeg
  local input="$1"
  local output="${2:-$(default_out "$input" "audio" "mp3")}"

  ffmpeg -y -i "$input" -vn -acodec libmp3lame -q:a 2 "$output"
  echo "Extracted audio: $output"
}

main() {
  if [ "$#" -lt 1 ]; then
    usage
    exit 1
  fi

  local subcmd="$1"
  shift

  case "$subcmd" in
    trim) cmd_trim "$@" ;;
    merge) cmd_merge "$@" ;;
    compress) cmd_compress "$@" ;;
    reels) cmd_reels "$@" ;;
    silence-cut) cmd_silence_cut "$@" ;;
    export-nle) cmd_export_nle "$@" ;;
    burn-subs) cmd_burn_subs "$@" ;;
    extract-audio) cmd_extract_audio "$@" ;;
    -h|--help|help) usage ;;
    *)
      echo "Unknown command: $subcmd" >&2
      usage
      exit 1
      ;;
  esac
}

main "$@"
