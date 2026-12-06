"""Turn demo/out/raw.mp4 + markers.json into demo/out/demo.mp4.

Long waiting phases (pipeline run, Harbor trials) are sped up, with an on-screen
label saying so. Slides from the submission deck open and close the video.
"""
import json
import subprocess
import sys
from pathlib import Path

DEMO = Path(__file__).resolve().parent
OUT = DEMO / "out"
SLIDES = DEMO / "slides"
W, H, FPS = 1280, 720, 24
FONT = "C\\:/Windows/Fonts/arial.ttf"
FIT = (f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
       f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x0c0c0c,fps={FPS},format=yuv420p")
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-an"]


def run(args):
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args])
    if proc.returncode:
        sys.exit(f"ffmpeg failed: {args}")


def slide(img: Path, secs: float, out: Path):
    run(["-loop", "1", "-t", str(secs), "-i", str(img), "-vf", FIT, *ENC, str(out)])


def segment(start: float, end: float, speed: float, out: Path, label: str | None):
    vf = f"setpts=PTS/{speed:.3f}," + FIT
    if label:
        text = label.replace(":", "\\:")
        vf += (f",drawtext=fontfile='{FONT}':text='{text}':x=w-tw-24:y=20:fontsize=26:"
               f"fontcolor=white:box=1:boxcolor=0xE07A1F@0.9:boxborderw=10")
    run(["-ss", f"{start:.2f}", "-to", f"{end:.2f}", "-i", str(OUT / "raw.mp4"), "-vf", vf, *ENC, str(out)])


def main():
    m = json.loads((OUT / "markers.json").read_text(encoding="utf-8-sig"))
    end = m["end"] + 4
    plan = [
        (m["start"], m["pipeline"], 1.0, None),
        (m["pipeline"], m["pipeline_done"], None, 100),   # target ~100 s on screen
        (m["pipeline_done"], m["inspect_done"], 1.0, None),
        (m["inspect_done"], m["harbor_done"], None, 55),  # target ~55 s
        (m["harbor_done"], end, 1.0, None),
    ]
    parts = []
    tmp = OUT / "parts"
    tmp.mkdir(exist_ok=True)
    for i, (img, secs) in enumerate([("slide-01.png", 4), ("slide-05.png", 7), ("slide-07.png", 7)]):
        p = tmp / f"a{i}.mp4"
        slide(SLIDES / img, secs, p)
        parts.append(p)
    for i, (a, b, speed, target) in enumerate(plan):
        if b - a < 0.5:
            continue
        if speed is None:
            speed = max(1.0, (b - a) / target)
        label = f"{speed:.0f}x speed" if speed > 1.5 else None
        p = tmp / f"s{i}.mp4"
        segment(a, b, speed, p, label)
        parts.append(p)
    p = tmp / "z.mp4"
    slide(SLIDES / "slide-10.png", 9, p)
    parts.append(p)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{x.as_posix()}'\n" for x in parts), encoding="utf-8")
    run(["-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(OUT / "demo.mp4")])
    dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                          str(OUT / "demo.mp4")], capture_output=True, text=True).stdout.strip()
    print(f"wrote {OUT / 'demo.mp4'} ({float(dur):.0f} s)")


if __name__ == "__main__":
    main()
