"""build the hackathon demo video.

writes demo/hackathon-demo.mp4. needs the demo server on 127.0.0.1:8765,
edge-tts, pillow, playwright, and ffmpeg. captions stay lowercase.
"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import time
from pathlib import Path

import edge_tts
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "demo" / "hackathon-demo.mp4"
BUILD = Path("/tmp/uplift-demo-build")
BASE = "http://127.0.0.1:8765"
VOICE = "en-US-AndrewNeural"
W, H = 1920, 1080
FPS = 30
BAR = 210

BG = (243, 240, 232)
INK = (28, 25, 21)
MUTED = (90, 82, 70)
CARD = (255, 253, 248)
LINE = (227, 220, 207)
GREEN = (13, 107, 61)
AMBER = (255, 244, 204)
AMBER_LINE = (230, 212, 138)

FONT = "/usr/share/fonts/truetype/macos/Inter-Regular.ttf"
FONT_MED = "/usr/share/fonts/truetype/macos/Inter-Medium.ttf"
FONT_SEMI = "/usr/share/fonts/truetype/macos/Inter-SemiBold.ttf"

# say and caption are the same words, so the voice matches the burned text.
BEATS = [
    {
        "id": "hook",
        "kind": "card",
        "kicker": "operator uplift",
        "title": "the photo decides if you get rewarded.",
        "body": "over 2,000 people already prove a goal this way.",
        "say": "two thousand people already prove a goal with a photo. this check decides if they get rewarded.",
    },
    {
        "id": "problem",
        "kind": "card",
        "kicker": "the problem",
        "title": "one model used to make the whole call.",
        "body": "a person sets a commitment deposit, then sends a live photo. operator uplift is that app. the team describes over 2,000 users.",
        "say": "operator uplift is a goal accountability app. the team describes over two thousand users. a person sets a commitment deposit on a goal, then sends a live photo. one hosted model used to make the whole call.",
    },
    {
        "id": "why",
        "kind": "card",
        "kicker": "why bittensor",
        "title": "miners compete. a validator can say no.",
        "body": "subnet 34 writes the rubric and never sees the photo. subnet 64 looks at it. a rubber stamp gets no weight.",
        "say": "a proof verdict is a job miners can compete for. subnet 34 writes the rubric and never sees the photo. subnet 64 looks at the photo. the validator gives that answer weight, and it gives none to a rubber stamp or a replay.",
    },
    {
        "id": "arch-34",
        "kind": "diagram",
        "step": 34,
        "say": "subnet 34 is yugos. it reads the rules and writes the checks. the photo stays out.",
    },
    {
        "id": "arch-64",
        "kind": "diagram",
        "step": 64,
        "say": "subnet 64 is chutes. it returns pass or fail, with a reason, and it has to commit to the image hash.",
    },
    {
        "id": "arch-val",
        "kind": "diagram",
        "step": "val",
        "say": "the validator scores that answer. a rubber stamp and a replay are local traps, not extra subnets. they should leave with weight zero.",
    },
    {
        "id": "honest",
        "kind": "card",
        "kicker": "this recording",
        "title": "mock subnet answers. real scores.",
        "body": "no api key is set, so no miner saw the photo. the page says so. the validator still runs.",
        "say": "this recording uses mock subnet answers. no miner saw the photo. the page says so. the scores are still the real validator.",
    },
    {
        "id": "demo-open",
        "kind": "demo",
        "action": "ready",
        "caption": "the local proof check. a photo, a goal, and the rules.",
        "say": "here is the local proof check. a photo, a goal, and the rules.",
    },
    {
        "id": "demo-sample",
        "kind": "demo",
        "action": "sample",
        "caption": "the sample image is generated. it is not a real proof photo.",
        "say": "the sample image is generated. it is not a real proof photo. the goal is a morning run. the rules ask that the person is outside, and that shoes are visible.",
    },
    {
        "id": "demo-mock",
        "kind": "demo",
        "action": "review",
        "caption": "fail, on the mock path. chutes holds the weight. the rubber stamp and the replay hold zero.",
        "say": "the verdict is fail, on the mock path. chutes, netuid 64, holds the whole weight. the rubber stamp failed the blank control. the replay committed to a different image.",
    },
    {
        "id": "demo-hash",
        "kind": "demo",
        "action": "hashes",
        "caption": "yugos wrote the rubric. the response hash and the verdict hash are on the page. weights are not set on chain.",
        "say": "yugos, netuid 34, wrote the rubric. the response hash and the verdict hash sit under the round. these weights are not set on chain.",
    },
    {
        "id": "demo-theme",
        "kind": "demo",
        "action": "theme",
        "caption": "the same round, in the dark theme.",
        "say": "the same round, in the dark theme.",
    },
    {
        "id": "demo-fall",
        "kind": "demo",
        "action": "fallback",
        "caption": "timeout simulated. path fallback. no central key, so the reviewer fails closed, and no miner gets the weight.",
        "say": "simulate a timeout before the vision call. the path is fallback. subnet 64 did not answer. with no central key, the reviewer fails closed, so the photo does not pass, and no miner gets the weight.",
    },
    {
        "id": "close",
        "kind": "card",
        "kicker": "what's next",
        "title": "real photos, then the app.",
        "body": "a private trial keeps the current reviewer beside this one. weights here stay local until a validator can set them on chain.",
        "say": "next is a private trial on real photos. the current reviewer stays beside it. weights here are local until a validator can set them on chain.",
    },
]


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def wrap(draw: ImageDraw.ImageDraw, text: str, face: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        current = ""
        for word in paragraph.split():
            trial = word if not current else f"{current} {word}"
            if draw.textlength(trial, font=face) <= width:
                current = trial
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
    return lines


def new_canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGB", (W, H), BG)
    return image, ImageDraw.Draw(image)


def draw_kicker(draw: ImageDraw.ImageDraw, text: str, y: int) -> None:
    face = font(FONT_MED, 28)
    draw.text((120, y), text, font=face, fill=MUTED)


def render_card(beat: dict, path: Path) -> None:
    image, draw = new_canvas()
    kicker_face = font(FONT_MED, 28)
    title_face = font(FONT_SEMI, 72)
    body_face = font(FONT, 40)
    title_lines = wrap(draw, beat["title"], title_face, W - 240)
    body_lines = wrap(draw, beat["body"], body_face, W - 240)
    block_h = 70 + len(title_lines) * 86 + 20 + len(body_lines) * 56
    y = max(140, (H - block_h) // 2)
    draw.text((120, y), beat["kicker"], font=kicker_face, fill=MUTED)
    y += 78
    for line in title_lines:
        draw.text((120, y), line, font=title_face, fill=INK)
        y += 86
    y += 18
    for line in body_lines:
        draw.text((120, y), line, font=body_face, fill=INK)
        y += 56
    image.save(path)


def rounded_box(draw: ImageDraw.ImageDraw, box, fill, outline, width=3):
    draw.rounded_rectangle(box, radius=18, fill=fill, outline=outline, width=width)


def render_diagram(step, path: Path) -> None:
    image, draw = new_canvas()
    draw_kicker(draw, "architecture", 70)
    title_face = font(FONT_SEMI, 48)
    draw.text((120, 112), "two subnets, then a validator.", font=title_face, fill=INK)

    boxes = [
        ("photo", "photo and goal rules", "the person sends both"),
        (34, "subnet 34, yugos", "writes the rubric. the photo is not sent."),
        (64, "subnet 64, chutes", "looks at the photo and commits to the image hash."),
        ("val", "validator", "weight for a bound answer. zero for a rubber stamp or a replay."),
    ]
    x0, box_w, box_h = 120, 1680, 130
    y = 230
    label_face = font(FONT_SEMI, 34)
    sub_face = font(FONT, 28)
    for key, label, sub in boxes:
        active = key == step
        fill = CARD if not active else (255, 250, 236)
        outline = INK if active else LINE
        rounded_box(draw, (x0, y, x0 + box_w, y + box_h), fill, outline, 4 if active else 2)
        draw.text((x0 + 28, y + 24), label, font=label_face, fill=INK)
        draw.text((x0 + 28, y + 72), sub, font=sub_face, fill=MUTED)
        y += box_h + 28
        if key != "val":
            draw.line((W // 2, y - 28, W // 2, y), fill=MUTED, width=3)

    fall_active = step == "fall"
    note = "if the subnet miner misses the bar, the fallback answers or the check fails closed."
    note_fill = AMBER if fall_active else CARD
    note_outline = AMBER_LINE if fall_active else LINE
    rounded_box(draw, (120, 930, 1800, 1020), note_fill, note_outline, 4 if fall_active else 2)
    draw.text((148, 958), note, font=font(FONT_MED, 30), fill=INK)
    image.save(path)


def render_caption_bar(text: str, path: Path) -> None:
    image = Image.new("RGB", (W, BAR), BG)
    draw = ImageDraw.Draw(image)
    draw.line((0, 0, W, 0), fill=LINE, width=2)
    face = font(FONT_MED, 34)
    lines = wrap(draw, text, face, W - 200)
    y = 36
    for line in lines[:4]:
        draw.text((80, y), line, font=face, fill=INK)
        y += 44
    chip = "mock run. api keys are not set."
    chip_face = font(FONT_MED, 22)
    draw.text((80, BAR - 42), chip, font=chip_face, fill=GREEN)
    image.save(path)


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=nw=1:nk=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


async def synthesize(text: str, path: Path) -> None:
    last_error: Exception | None = None
    for attempt in range(4):
        try:
            communicate = edge_tts.Communicate(text, VOICE, rate="-6%")
            await communicate.save(str(path))
            return
        except Exception as exc:
            last_error = exc
            await asyncio.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"speech failed for {path.name}") from last_error


def still_segment(image: Path, audio: Path, dest: Path) -> None:
    run(
        [
            "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-i",
            str(image),
            "-i",
            str(audio),
            "-c:v",
            "libx264",
            "-tune",
            "stillimage",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(FPS),
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(dest),
        ]
    )


def inject_cursor(page) -> None:
    page.evaluate(
        """() => {
            const cursor = document.createElement('div');
            cursor.id = 'demo-cursor';
            cursor.style.cssText = [
                'position:fixed',
                'width:22px',
                'height:22px',
                'margin-left:-11px',
                'margin-top:-11px',
                'border:3px solid #1c1915',
                'border-radius:50%',
                'background:rgba(255,253,248,.85)',
                'z-index:99999',
                'pointer-events:none',
                'left:40px',
                'top:40px'
            ].join(';');
            document.body.appendChild(cursor);
            document.addEventListener('mousemove', (event) => {
                cursor.style.left = event.clientX + 'px';
                cursor.style.top = event.clientY + 'px';
            });
        }"""
    )


def move_click(page, locator) -> None:
    box = locator.bounding_box()
    if not box:
        locator.click()
        return
    x = box["x"] + box["width"] / 2
    y = box["y"] + min(box["height"] / 2, 24)
    page.mouse.move(x, y, steps=25)
    page.wait_for_timeout(250)
    page.mouse.click(x, y)


def park(page) -> None:
    page.mouse.move(28, 860, steps=18)


def record_demo(beats: list[dict], durations: dict[str, float]) -> tuple[Path, list[tuple[str, float]]]:
    marks: list[tuple[str, float]] = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            record_video_dir=str(BUILD / "raw"),
            record_video_size={"width": 1440, "height": 900},
            device_scale_factor=1,
        )
        page = context.new_page()
        started = time.perf_counter()

        def mark(name: str) -> None:
            marks.append((name, time.perf_counter() - started))

        page.goto(BASE + "/?theme=light", wait_until="networkidle")
        page.wait_for_selector("h1")
        inject_cursor(page)
        mark("video-open")
        for beat in beats:
            action = beat["action"]
            if action == "sample":
                move_click(page, page.get_by_role("button", name="use the sample image"))
                page.wait_for_function(
                    "document.querySelector('#status').textContent.includes('sample image ready')"
                )
            elif action == "review":
                move_click(page, page.get_by_role("button", name="review"))
                page.wait_for_function("document.querySelector('#path') && document.querySelector('#path').textContent === 'mock'")
                page.locator("[data-miner=replay]").evaluate("el => el.scrollIntoView({block:'nearest'})")
            elif action == "hashes":
                page.locator("#response-hash").evaluate("el => el.scrollIntoView({block:'center'})")
                page.wait_for_timeout(400)
            elif action == "theme":
                move_click(page, page.get_by_role("button", name="dark theme"))
                page.wait_for_function("document.documentElement.dataset.theme === 'dark'")
                page.locator("[data-miner=chutes]").evaluate("el => el.scrollIntoView({block:'center'})")
            elif action == "fallback":
                move_click(page, page.locator("label", has_text="simulate a subnet timeout"))
                page.wait_for_timeout(300)
                move_click(page, page.get_by_role("button", name="review"))
                page.wait_for_function("document.querySelector('#path').textContent === 'fallback'")
                page.locator("#banner").evaluate("el => el.scrollIntoView({block:'start'})")
            park(page)
            mark(beat["id"])
            hold_ms = int((durations[beat["id"]] + 0.55) * 1000)
            page.wait_for_timeout(hold_ms)
        mark("demo-end")
        page.wait_for_timeout(200)
        video = page.video
        context.close()
        browser.close()
        raw = Path(video.path())
    dest = BUILD / "demo-raw.webm"
    shutil.move(raw, dest)
    return dest, marks


def composite_demo(raw: Path, marks: list[tuple[str, float]], durations: dict[str, float], demo_beats: list[dict]) -> Path:
    mark_at = {name: t for name, t in marks}
    pieces = []
    audio_inputs = []
    for beat in demo_beats:
        start = mark_at[beat["id"]]
        end = mark_at["demo-end"] if beat is demo_beats[-1] else None
        # end is the next mark
        idx = [item["id"] for item in demo_beats].index(beat["id"])
        if idx + 1 < len(demo_beats):
            end = mark_at[demo_beats[idx + 1]["id"]]
        else:
            end = mark_at["demo-end"]
        clip = BUILD / f"clip-{beat['id']}.mp4"
        bar = BUILD / f"bar-{beat['id']}.png"
        render_caption_bar(beat["caption"], bar)
        run(
            [
                "ffmpeg",
                "-y",
                "-ss",
                f"{start:.3f}",
                "-to",
                f"{end:.3f}",
                "-i",
                str(raw),
                "-i",
                str(bar),
                "-filter_complex",
                "[0:v]scale=1920:870:force_original_aspect_ratio=decrease,pad=1920:870:(ow-iw)/2:(oh-ih)/2:color=0xf3f0e8[v];[v][1:v]vstack=inputs=2[out]",
                "-map",
                "[out]",
                "-an",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-r",
                str(FPS),
                str(clip),
            ]
        )
        pieces.append(clip)
        audio_inputs.append((BUILD / f"{beat['id']}.m4a", durations[beat["id"]]))
    # build one silent video then add speech aligned to the start of each hold.
    # each clip begins at the mark, and speech should start once the action has settled,
    # which is the beginning of the clip. the hold is speech + 0.55s, so speech fits.
    concat = BUILD / "demo-video.txt"
    concat.write_text("".join(f"file '{clip}'\n" for clip in pieces))
    silent = BUILD / "demo-silent.mp4"
    run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat),
            "-c",
            "copy",
            str(silent),
        ]
    )
    # place each speech at the start of its clip
    offset = 0.0
    cmd = ["ffmpeg", "-y", "-i", str(silent)]
    filters = []
    for index, clip in enumerate(pieces):
        cmd.extend(["-i", str(BUILD / f"{demo_beats[index]['id']}.m4a")])
        delay = int(offset * 1000)
        filters.append(f"[{index + 1}:a]adelay={delay}|{delay},apad=pad_dur=1[a{index}]")
        offset += probe_duration(clip)
    video_len = probe_duration(silent)
    mix = "".join(f"[a{i}]" for i in range(len(pieces)))
    filters.append(
        f"{mix}amix=inputs={len(pieces)}:normalize=0:duration=longest:dropout_transition=0,"
        f"apad=whole_dur={video_len:.3f}[a]"
    )
    dest = BUILD / "demo-with-audio.mp4"
    cmd.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "0:v",
            "-map",
            "[a]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-t",
            f"{video_len:.3f}",
            str(dest),
        ]
    )
    run(cmd)
    return dest


def main() -> None:
    if BUILD.exists():
        shutil.rmtree(BUILD)
    BUILD.mkdir(parents=True)
    (BUILD / "raw").mkdir()
    banned = ("\u2014", "\u2013", "gamble", "gambling", "wager", "jackpot")
    for beat in BEATS:
        blob = " ".join(str(beat.get(key, "")) for key in ("say", "caption", "body", "title", "kicker")).lower()
        for word in banned:
            if word in blob:
                raise SystemExit(f"banned text in {beat['id']}: {word}")

    async def all_speech() -> None:
        for beat in BEATS:
            await synthesize(beat["say"], BUILD / f"{beat['id']}.mp3")
            await asyncio.sleep(0.4)

    asyncio.run(all_speech())
    durations: dict[str, float] = {}
    for beat in BEATS:
        mp3 = BUILD / f"{beat['id']}.mp3"
        m4a = BUILD / f"{beat['id']}.m4a"
        # a little tail so the last word is not cut
        run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(mp3),
                "-af",
                "apad=pad_dur=0.35",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                str(m4a),
            ]
        )
        durations[beat["id"]] = probe_duration(m4a)

    segments: list[Path] = []
    for beat in BEATS:
        if beat["kind"] == "demo":
            continue
        image = BUILD / f"{beat['id']}.png"
        if beat["kind"] == "card":
            render_card(beat, image)
        else:
            render_diagram(beat["step"], image)
        dest = BUILD / f"seg-{beat['id']}.mp4"
        still_segment(image, BUILD / f"{beat['id']}.m4a", dest)
        segments.append(dest)

    demo_beats = [beat for beat in BEATS if beat["kind"] == "demo"]
    raw, marks = record_demo(demo_beats, durations)
    (BUILD / "marks.txt").write_text("\n".join(f"{name} {t:.3f}" for name, t in marks) + "\n")
    demo_video = composite_demo(raw, marks, durations, demo_beats)

    ordered = []
    demo_inserted = False
    for beat in BEATS:
        if beat["kind"] == "demo":
            if not demo_inserted:
                ordered.append(demo_video)
                demo_inserted = True
            continue
        ordered.append(BUILD / f"seg-{beat['id']}.mp4")

    concat = BUILD / "all.txt"
    concat.write_text("".join(f"file '{path}'\n" for path in ordered))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(FPS),
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            str(OUT),
        ]
    )
    total = probe_duration(OUT)
    print(f"wrote {OUT}")
    print(f"duration {total:.2f}s")
    for beat in BEATS:
        name = beat["id"]
        print(f"  {name} {durations[name]:.2f}s")


if __name__ == "__main__":
    main()
