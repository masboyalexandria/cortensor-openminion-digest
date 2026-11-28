"""Render a silent screen-recording-style demo video (1280x720, no camera).

Reads a terminal transcript (the real agent run log) and renders it as a
dark terminal window, line by line, then shows the digest file contents.
Usage: python3 make_video.py <transcript.txt> <digest.md> <out.mp4>
"""
import subprocess
import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720
BG = (18, 18, 24)
FG = (220, 220, 220)
GREEN = (110, 220, 130)
CYAN = (110, 200, 235)
YELLOW = (235, 210, 110)
DIM = (140, 140, 150)
FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 20)
TITLE_FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 40)
SMALL_FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 16)


def frame(lines, title_bar="mas@maya-vm: ~/workspace/cortensor-hackathon"):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 44], fill=(38, 38, 48))
    d.ellipse([18, 15, 32, 29], fill=(255, 95, 86))
    d.ellipse([40, 15, 54, 29], fill=(255, 189, 46))
    d.ellipse([62, 15, 76, 29], fill=(39, 201, 63))
    d.text((90, 12), title_bar, font=SMALL_FONT, fill=DIM)
    y = 62
    for text, color in lines:
        for chunk in textwrap.wrap(text, width=86, replace_whitespace=False,
                                   drop_whitespace=False) or [""]:
            d.text((24, y), chunk, font=FONT, fill=color)
            y += 28
            if y > H - 30:
                return img
    return img


def title_frame(main, sub):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((80, 250), main, font=TITLE_FONT, fill=FG)
    d.text((80, 320), sub, font=FONT, fill=CYAN)
    d.text((80, 660), "Cortensor Hackathon #5  •  OpenMinion 0.1 Python SDK  •  silent demo",
           font=SMALL_FONT, fill=DIM)
    return img


def main():
    transcript_path, digest_path, out_path = sys.argv[1:4]
    transcript = Path(transcript_path).read_text().splitlines()
    digest = Path(digest_path).read_text().splitlines()
    frames_dir = Path("/tmp/digest-video-frames")
    frames_dir.mkdir(exist_ok=True)

    # Clean transcript: strip ANSI, drop empty runs, cap length.
    clean = []
    for line in transcript:
        line = "".join(ch for ch in line if ch.isprintable() or ch == " ")
        if line.strip() == "" and (not clean or clean[-1][0].strip() == ""):
            continue
        clean.append(line.rstrip())
    clean = clean[:120]

    fps = 10
    frames = []

    def add(img, seconds):
        frames.append((img, int(seconds * fps)))

    # 1. Title card (6s)
    add(title_frame("OpenMinion Digest Agent",
                    "Watches public GitHub repos, writes a dated digest."), 6)
    # 2. Setup command + run (typed terminal, reveal line by line)
    shown = []
    cmd_lines = [
        ("$ ollama pull qwen2.5:1.5b   # local model, no API key", GREEN),
        ("$ bash scripts/setup_ollama.sh", GREEN),
        ("Wrote .openminion/agents.json (model: qwen2.5:1.5b)", FG),
        ("$ python -m digest_agent --full", GREEN),
    ]
    for text, color in cmd_lines:
        shown.append((text, color))
        add(frame(list(shown)), 0.7)
    # 3. Transcript reveal (0.8s per line, keep last ~20 lines visible)
    for line in clean:
        color = FG
        if line.startswith("[digest-agent]"):
            color = CYAN
        elif "FAILED" in line or "ERROR" in line:
            color = YELLOW
        shown.append((line, color))
        shown = shown[-20:]
        add(frame(list(shown)), 0.8)
    add(frame(list(shown)), 3)
    # 3b. Outcome caption (on-screen narration, not log output): the first
    # save was rejected by the guard for being too short; the agent
    # corrected it and saved the real digest. The turn then timed out in
    # finalization, after the file was written.
    add(title_frame("Digest written: 214 bytes",
                    "First save rejected (too short) -> agent corrected it."), 6)
    # 3c. How it works (pipeline overview)
    pipe = [
        ("How it works", CYAN),
        ("", FG),
        ("1. fetch_repo_activity  -> public GitHub API, no auth", FG),
        ("2. read_previous_digest -> dedup against last digest", FG),
        ("3. save_digest          -> writes digest-YYYY-MM-DD.md", FG),
        ("   guard: rejects digests under 100 chars", DIM),
        ("", FG),
        ("Tools: @tool functions on OpenMinion 0.1 Agent", FG),
        ("Model: qwen2.5:1.5b, local Ollama, CPU-only", FG),
    ]
    add(frame(pipe), 9)
    # 4. Digest file view
    shown2 = [("$ cat output/" + Path(digest_path).name, GREEN)]
    for line in digest[:22]:
        shown2.append((line, FG))
    add(frame(shown2, title_bar="mas@maya-vm: digest output"), 20)
    # 5. Tests
    shown3 = [("$ python -m pytest tests/ -q", GREEN),
              (".......", FG),
              ("7 passed", GREEN)]
    add(frame(shown3), 6)
    # 6. End card (8s)
    add(title_frame("Repo: github.com/masboyalexandria/",
                    "cortensor-openminion-digest"), 8)

    # Write frames. Each image gets an explicit 0.1s duration (10 fps);
    # without durations the concat demuxer drops almost all frames.
    # The last file is repeated once: concat ignores the final entry's
    # duration unless the file appears again.
    idx = 0
    listing = frames_dir / "frames.txt"
    last_path = None
    with open(listing, "w") as fh:
        for img, count in frames:
            for _ in range(count):
                path = frames_dir / f"f{idx:05d}.png"
                img.save(path)
                fh.write(f"file '{path}'\n")
                fh.write("duration 0.1\n")
                last_path = path
                idx += 1
    with open(listing, "a") as fh:
        fh.write(f"file '{last_path}'\n")
    total = idx / fps
    print(f"frames: {idx}, duration: {total:.1f}s")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
        "-vf", "format=yuv420p", "-c:v", "libx264", "-r", str(fps),
        "-movflags", "+faststart", out_path,
    ], check=True, capture_output=True, text=True)
    print("wrote", out_path)


if __name__ == "__main__":
    main()
