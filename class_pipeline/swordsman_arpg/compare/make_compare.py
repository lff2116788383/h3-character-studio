# -*- coding: utf-8 -*-
"""临时对比: crescent-traveler v1 vs swordsman_arpg 的 right walk 27 帧并排拼图。
上排 crescent(H3 产线), 下排 arpg(GPT 产线), 每帧 128x128 缩略, 灰底衬透明。
另输出关键相位放大对比图(contact/passing 各 2 帧, 256x256 原尺寸)。
"""
from pathlib import Path
from PIL import Image, ImageDraw

CRES = Path(r"E:\work\hd2d-mmo\client\assets\characters\crescent-traveler\v1\right\frames")
ARPG = Path(r"E:\work\h3-character-studio\class_pipeline\swordsman_arpg\client_contract\right\frames")
OUT = Path(r"E:\work\h3-character-studio\class_pipeline\swordsman_arpg\compare")
OUT.mkdir(exist_ok=True)

THUMB = 128
cres = [Image.open(CRES / f"{i:05d}.png").convert("RGBA") for i in range(27)]
arpg = [Image.open(ARPG / f"{i:05d}.png").convert("RGBA") for i in range(27)]


def grid_strip(frames: list, y0: int, canvas: Image.Image) -> Image.Image:
    for i, f in enumerate(frames):
        t = f.resize((THUMB, THUMB), Image.LANCZOS)
        canvas.paste(t, (i * (THUMB + 2) + 2, y0), t)
    return canvas


W = 27 * (THUMB + 2) + 2
H = 2 * (THUMB + 16) + 30
canvas = Image.new("RGB", (W, H), (32, 34, 38))
d = ImageDraw.Draw(canvas)
d.text((6, 4), "crescent-traveler v1 (H3: ComfyUI 56->27 frames, 24fps)", fill=(200, 200, 210))
grid_strip(cres, 16, canvas)
d.text((6, THUMB + 20), "swordsman_arpg (GPT gpt-image-2 direct-out, 24fps)", fill=(160, 210, 160))
grid_strip(arpg, THUMB + 32, canvas)
canvas.save(OUT / "walk_27_compare.png", optimize=True)

# 关键相位放大对比: contact(R)=f0, passing=f6/f7, contact(L)=f13, passing=f20, loop-closure=f26
KEY = [0, 7, 13, 20, 26]
KW, KH = 256, 256
w2 = len(KEY) * (KW + 4) + 4
h2 = 2 * (KH + 14) + 16
c2 = Image.new("RGB", (w2, h2), (32, 34, 38))
d2 = ImageDraw.Draw(c2)
d2.text((6, 2), "key phases: contact-R / passing / contact-L / passing / loop-closure  (top: crescent, bottom: arpg)", fill=(200, 200, 210))
for j, idx in enumerate(KEY):
    for row, (frames, y) in enumerate([(cres, 16), (arpg, KH + 28)]):
        f = frames[idx].resize((KW, KH), Image.LANCZOS)
        c2.paste(f, (4 + j * (KW + 4), y), f)
c2.save(OUT / "walk_keyphase_compare.png", optimize=True)
print(f"[done] {OUT / 'walk_27_compare.png'}")
print(f"[done] {OUT / 'walk_keyphase_compare.png'}")

# 量化: 每帧内容 bbox 高度(角色像素高)与 alpha 覆盖率, 看两套的尺寸/体量差异
import numpy as np
for name, frames in [("crescent", cres), ("arpg", arpg)]:
    heights, covers = [], []
    for f in frames:
        a = np.asarray(f)[..., 3]
        ys = np.nonzero((a > 10).any(axis=1))[0]
        heights.append(int(ys[-1] - ys[0] + 1) if len(ys) else 0)
        covers.append(round(float((a > 128).mean()), 3))
    print(f"[{name}] height min/mean/max = {min(heights)}/{sum(heights)//27}/{max(heights)}  "
          f"cover mean = {round(sum(covers)/27, 3)}")
