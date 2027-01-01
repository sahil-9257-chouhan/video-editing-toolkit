# Video Editing Toolkit

Complete open-source video editing toolkit built around popular GitHub video editing projects:
- **[FFmpeg](https://github.com/FFmpeg/FFmpeg)** — Trimming, merging, compressing, Reels/Shorts `9:16` cropping, audio extraction, and subtitle burn-in
- **[Auto-Editor](https://github.com/WyattBlue/auto-editor)** — Automatic silence/dead-air cutting and timeline export for DaVinci Resolve, Premiere Pro, and Final Cut Pro
- **[Faster-Whisper](https://github.com/SYSTRAN/faster-whisper)** — Fast AI speech-to-text subtitle (`.srt`) generation + optional FFmpeg burn-in
- **[MoviePy v2](https://github.com/Zulko/moviepy)** — Python batch editing (trim, merge clips, background music mixing, text overlay)
- **[Remotion v4](https://github.com/remotion-dev/remotion)** — React/TypeScript motion graphics & animated intro/title cards (`16:9` YouTube & `9:16` Reels)

---

## Kaunsi File Kis Liye Add Ki Gayi Hai (File Guide)

| File | Kis kaam aati hai (Purpose) |
| :--- | :--- |
| `.gitignore` | Badi video/audio files (`.mp4`, `.mov`, `.mp3`, `.srt`) aur `.venv`/`node_modules` ko GitHub par upload hone se rokta hai. |
| `setup_mac.sh` | macOS par Homebrew, `ffmpeg`, `node`, aur Python virtual environment (`.venv`) + dependencies install karne ka setup script. |
| `ffmpeg-scripts/video_tools.sh` | Daily video editing CLI: `trim`, `merge`, `compress`, `reels` (`9:16`), `silence-cut` (`auto-editor`), `export-nle` (Resolve/Premiere/FCP XML), `burn-subs`, `extract-audio`. |
| `subtitles/auto_captions.py` | Video/audio se AI auto-captions (`.srt`) generate karta hai (`faster-whisper` se) aur `--burn` se video par hardcode bhi kar deta hai. |
| `python-moviepy/requirements.txt` | Python tools (`auto-editor`, `faster-whisper`, `moviepy>=2.0.0`) ki dependency list. |
| `python-moviepy/batch_editor.py` | Python script jo multiple clips jorta hai, background music mix karta hai (low volume ke saath), aur title overlay lagata hai. |
| `remotion/package.json` | Remotion v4 + React + TypeScript dependencies aur `dev`/`build` scripts. |
| `remotion/tsconfig.json` | Remotion TypeScript compiler settings (`react-jsx`, `bundler`). |
| `remotion/remotion.config.ts` | Remotion render configuration (`@remotion/cli/config`). |
| `remotion/src/index.ts` | Remotion entry point jo `Root` component register karta hai. |
| `remotion/src/Root.tsx` | `YouTubeTitle` (`1920x1080`) aur `ReelsIntro` (`1080x1920`) compositions register karta hai. |
| `remotion/src/TitleCard.tsx` | Spring-animated React motion graphics template (intro/outro title card). |

---

## macOS Setup (One-Time)

1. Install Xcode Command Line Tools (if `git` / `python3` prompt for developer tools):
   ```bash
   xcode-select --install
   ```
2. Install Homebrew (if not installed), then run:
   ```bash
   chmod +x setup_mac.sh ffmpeg-scripts/video_tools.sh
   ./setup_mac.sh
   ```

---

## Quick Usage Examples

### 1. FFmpeg & Auto-Editor (`ffmpeg-scripts/video_tools.sh`)
```bash
# Cut silence automatically
./ffmpeg-scripts/video_tools.sh silence-cut raw.mp4

# Export timeline XML for DaVinci Resolve or Premiere Pro
./ffmpeg-scripts/video_tools.sh export-nle raw.mp4 resolve

# Convert 16:9 horizontal video to 9:16 Reels/Shorts (1080x1920)
./ffmpeg-scripts/video_tools.sh reels input.mp4 reels_out.mp4

# Trim from 00:00:10 to 00:00:45 without re-encoding
./ffmpeg-scripts/video_tools.sh trim input.mp4 00:00:10 00:00:45 clip.mp4

# Merge multiple clips
./ffmpeg-scripts/video_tools.sh merge final.mp4 clip1.mp4 clip2.mp4 clip3.mp4

# Compress video (CRF 23 default; higher CRF = smaller file)
./ffmpeg-scripts/video_tools.sh compress big.mp4 26 small.mp4
```

### 2. AI Auto-Captions (`subtitles/auto_captions.py`)
```bash
source .venv/bin/activate
# Generate .srt only
python3 subtitles/auto_captions.py video.mp4 --model small

# Generate .srt in Hindi and burn captions onto output video
python3 subtitles/auto_captions.py video.mp4 --language hi --burn
```

### 3. Python Batch Editor (`python-moviepy/batch_editor.py`)
```bash
source .venv/bin/activate
python3 python-moviepy/batch_editor.py \
  --clips clip1.mp4 clip2.mp4 \
  --bgm music.mp3 --bgm-volume 0.18 \
  --title "Episode 1" --font "/System/Library/Fonts/Supplemental/Arial.ttf" \
  -o final_edit.mp4
```

### 4. Remotion Motion Graphics (`remotion/`)
```bash
cd remotion
npm install
npm run dev          # Opens Remotion Studio in browser
npm run build        # Renders YouTubeTitle to out/youtube-title.mp4
npm run build:reels  # Renders ReelsIntro (1080x1920) to out/reels-intro.mp4
```
