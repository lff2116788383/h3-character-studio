# -*- coding: utf-8 -*-
"""B 混合路线: 特写动作 HD 构建——2行×4格 sheet → 8 帧资产覆盖 assets/<dir>/<motion>.png。

切格策略: HD 单格 384px 内角色画得满格, 生成网格常有 ±半格偏移, 固定等分会切掉
肢体边缘 → 沿 alpha 投影自适应找内容谷线(在等分线±窗口内), 无谷回退等分线。
复用 build_transparent_assets 的清理/QC; manifest 按 direction 累积 update,
契约导出端无需改动(帧数仍 8)。

用法:
  python build_hd_clip.py --motion attack1 [--direction right] [--version 1]
"""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_transparent_assets import clean_cell, qc_row  # noqa: E402
from build_class_assets import align_frames  # noqa: E402

COLS, ROWS = 4, 2
LAYOUT = Path(__file__).resolve().parent.parent / "swordsman_arpg" / "layout_arpg.py"
_spec = importlib.util.spec_from_file_location("arpg_layout", LAYOUT)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
MOTION_META = _mod.MOTION_META


def _segments(profile: np.ndarray, thresh: float = 0.02, min_gap: int = 24) -> list[tuple[int, int]]:
    """投影 → 内容段列表(连续 >thresh 区间, 间隙 <min_gap 合并)。"""
    on = profile > thresh
    segs = []
    start = None
    for i, v in enumerate(on):
        if v and start is None:
            start = i
        elif not v and start is not None:
            segs.append([start, i])
            start = None
    if start is not None:
        segs.append([start, len(on)])
    if not segs:
        return []
    merged = [segs[0]]
    for s in segs[1:]:
        if s[0] - merged[-1][1] < min_gap:
            merged[-1][1] = s[1]
        else:
            merged.append(s)
    return [(a, b) for a, b in merged]


def _fit_count(segs: list, k: int) -> list:
    """段数 ≠ k 时修正: 多则合并最窄相邻段, 少则按宽拆最大段(迭代到凑齐)。"""
    segs = list(segs)
    guard = 0
    while len(segs) != k and guard < 32:
        guard += 1
        if len(segs) > k:
            widths = [b - a for a, b in segs]
            i = int(np.argmin([widths[i] + (widths[i + 1] if i + 1 < len(widths) else 0)
                               for i in range(len(segs) - 1)]))
            segs[i] = (segs[i][0], segs[i + 1][1])
            del segs[i + 1]
        else:
            widths = [b - a for a, b in segs]
            i = int(np.argmax(widths))
            a, b = segs[i]
            mid = (a + b) // 2
            segs[i:i + 1] = [(a, mid), (mid, b)]
    return segs


def smart_split(img: Image.Image) -> list[Image.Image]:
    """2行×4格连通段切分: 行投影找 2 个内容带, 每带列投影找 4 个内容块按块切。
    GPT 不保证角色均匀铺满画布(实测有整行偏移/留白), 按内容块切才是稳的。"""
    a = np.asarray(img)[..., 3] > 10
    h, w = a.shape
    row_segs = _fit_count(_segments(a.mean(axis=1)), ROWS)
    frames = []
    for (y0, y1) in row_segs:
        col_segs = _fit_count(_segments(a[y0:y1].mean(axis=0)), COLS)
        for (x0, x1) in col_segs:
            frames.append(img.crop((x0, y0, x1, y1)))
    return frames


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--class-dir", type=Path,
                    default=Path(__file__).resolve().parent.parent / "swordsman_arpg")
    ap.add_argument("--motion", required=True)
    ap.add_argument("--direction", default="right", choices=["right", "up", "down"])
    ap.add_argument("--version", type=int, default=1)
    ap.add_argument("--cell", type=int, nargs=2, default=(256, 256))
    args = ap.parse_args()
    cd = args.class_dir

    sheet_path = cd / "sheets" / f"hd_{args.motion}_v{args.version}.png"
    if not sheet_path.exists():
        raise SystemExit(f"缺少 sheet: {sheet_path}")
    img = Image.open(sheet_path).convert("RGBA")
    w, h = img.size
    print(f"[src] {sheet_path.name} {w}x{h} smart-split {COLS}x{ROWS}")

    frames = [clean_cell(f) for f in smart_split(img)]
    # QC 需要同尺寸 mask: 底对齐贴到统一画布后再算(资产本身走 align_frames)
    max_w = max(f.width for f in frames)
    max_h = max(f.height for f in frames)
    qc_frames = []
    for f in frames:
        c = Image.new("RGBA", (max_w, max_h), (0, 0, 0, 0))
        c.paste(f, ((max_w - f.width) // 2, max_h - f.height), f)
        qc_frames.append(c)
    qc = qc_row(qc_frames)
    print(f"[qc] {args.motion}: mean_iou={qc['adjacent_iou_mean']} loop={qc['loop_closure_iou']} "
          f"foot_spread={qc['foot_spread_px']} empty={qc['empty_cells']}")
    if qc["empty_cells"]:
        print(f"[warn] 有空格, 建议抽卡重跑 gen_hd_clip.py --motion {args.motion}")

    aligned = align_frames(frames, *args.cell)
    cw2, ch2 = aligned[0].size
    sheet = Image.new("RGBA", (cw2 * len(aligned), ch2), (0, 0, 0, 0))
    for i, f in enumerate(aligned):
        sheet.paste(f, (i * cw2, 0), f)
    out_dir = cd / "assets" / args.direction
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{args.motion}.png"
    sheet.save(out, optimize=True)

    mp = cd / "assets" / "manifest.json"
    manifest = json.loads(mp.read_text(encoding="utf-8")) if mp.exists() else {
        "schema": "class-assets-v2", "class": cd.name, "directions": {}}
    d_entry = manifest["directions"].setdefault(args.direction, {
        "source_sheets": [], "pipeline": "transparent-native-hd", "motions": {}})
    d_entry["pipeline"] = "transparent-native+hd-mixed"
    d_entry.setdefault("motions", {})
    tag = f"hd_{args.motion}_v{args.version}.png"
    if tag not in d_entry.setdefault("source_sheets", []):
        d_entry["source_sheets"].append(tag)
    meta = MOTION_META.get(args.motion, {})
    d_entry["motions"][args.motion] = {
        "sheet": out.name, "cols": len(aligned), "frames": len(aligned),
        "cell": [cw2, ch2],
        "fps": meta.get("fps", 8), "loop": meta.get("loop", False),
        "hd": True, "src_grid": f"{COLS}x{ROWS}",
    }
    mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[done] {out} → manifest( HD 覆盖 {args.motion}, fps={meta.get('fps', 8)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
