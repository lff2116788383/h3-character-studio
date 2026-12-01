# -*- coding: utf-8 -*-
"""Step 4t(透明直出): 透明 64 格 sheet → 每动作透明 sprite 资产 + manifest。

与 build_class_assets.py(品红链)的区别: 输入已是真 RGBA, **零抠图**——
无 matte/despill/腐蚀, 仅三步轻处理:
  1. alpha<10 归零(去噪)
  2. 二次连通域过滤删孤立碎块(透明直出偶发游离噪点, 面积阈值删)
  3. 脚底/水平对齐(同品红链 align_frames, 帧间稳定)
QC 用 alpha 直接算: 空格检测/相邻 IoU/脚底差, 比品红链的背景重估更简单可靠。

用法:
  python build_transparent_assets.py --class-dir swordsman \
      --sheet sheets/all_in_one_transparent_v1.png [--cell 256 256] \
      [--direction right]
  python build_transparent_assets.py --class-dir swordsman_arpg \
      --sheet sheets/all_in_one_transparent_b1_v1.png --batch 1 \
      --layout swordsman_arpg/layout_arpg.py --direction right
输出: assets/<direction>/<motion>.png + assets/manifest.json(class-assets-v2,
      directions.<direction> 聚合, 多锅跑同名 direction 时 motions 累积不覆盖)
      + sheets/transparent_rows_<tag>.png
"""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import cv2
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_class_assets import ROW_LAYOUT, COLS, EMPTY_ROWS, align_frames  # noqa: E402


def load_layout(path: Path) -> dict:
    """外置布局: ROW_LAYOUT(同名多行=同动作续行)、MOTION_META(fps/loop)、
    EMPTY_ROWS_ARPG、IDENTITY_ARPG(目检用)。"""
    spec = importlib.util.spec_from_file_location("arpg_layout", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return {
        "ROW_LAYOUT": list(mod.ROW_LAYOUT),
        "MOTION_META": dict(getattr(mod, "MOTION_META", {})),
        "EMPTY_ROWS": set(getattr(mod, "EMPTY_ROWS_ARPG", set())),
        "IDENTITY": getattr(mod, "IDENTITY_ARPG", ""),
    }


def clean_cell(cell: Image.Image) -> Image.Image:
    """透明原生清理: alpha<10 归零 + 小连通域删除。不动边缘(保留原生抗锯齿)。"""
    arr = np.asarray(cell).copy()
    alpha = arr[..., 3].astype(np.uint8)
    alpha[alpha < 10] = 0
    n, labels, stats, _ = cv2.connectedComponentsWithStats((alpha > 0).astype(np.uint8), 8)
    min_area = max(25, int(0.0004 * alpha.size))
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] < min_area:
            alpha[labels == i] = 0
    arr[..., 3] = alpha
    return Image.fromarray(arr, "RGBA")


def apply_row_fixes(cd: Path, rows: dict, cw: int, direction: str = "right",
                    row_layout=None) -> dict:
    """补行条整行替换(取最新 <motion>_row_fix_transparent[_<direction>]_v*.png)。

    透明原生做法: alpha 内容带裁上下空白 → 等比缩放到主 sheet 宽度 → 切 8 格。
    替换后帧高可与主 sheet 不同, 脚底对齐统一交给 align_frames, 无需手工补齐。
    (对应品红链 build_class_assets.load_sheet_rows 的 row_fix 逻辑, 透明版免背景估计)
    方向匹配: right 补行条无后缀, up/down 带方向后缀(与 gen_row --facing 命名一致)。
    多行动作(walk 等跨行动作)不适用单行补条, 跳过并提示重抽。
    """
    multi = {}
    if row_layout:
        for motion, _ in row_layout:
            multi[motion] = multi.get(motion, 0) + 1
    for motion in list(rows):
        pattern = (f"sheets/{motion}_row_fix_transparent_v*.png" if direction == "right"
                   else f"sheets/{motion}_row_fix_transparent_{direction}_v*.png")
        fixes = sorted(cd.glob(pattern), key=lambda p: p.stat().st_mtime)
        if not fixes:
            continue
        if multi.get(motion, 1) > 1:
            print(f"[skip] {motion} 是多行动作({multi[motion]} 行), 补行条不适用, 请重抽对应锅")
            continue
        fix = Image.open(fixes[-1]).convert("RGBA")
        a = np.asarray(fix)[..., 3]
        ys = np.nonzero((a > 10).any(axis=1))[0]
        if len(ys):
            fix = fix.crop((0, int(ys[0]), fix.width, int(ys[-1]) + 1))
        s = (COLS * cw) / fix.width
        fix = fix.resize((COLS * cw, max(1, round(fix.height * s))), Image.LANCZOS)
        rows[motion] = [clean_cell(fix.crop((c * cw, 0, (c + 1) * cw, fix.height)))
                        for c in range(COLS)]
        print(f"[fix] {motion} ← {fixes[-1].name} (补行整行替换)")
    return rows


def qc_row(cells: list[Image.Image]) -> dict:
    """alpha 直读 QC: 覆盖率/空格/相邻 IoU/循环闭合/脚底差。"""
    masks = [np.asarray(c)[..., 3] > 128 for c in cells]
    cover = [float(m.mean()) for m in masks]
    empty = [i for i, c in enumerate(cover) if c < 0.02]
    ious = []
    for i in range(len(masks) - 1):
        inter = np.logical_and(masks[i], masks[i + 1]).sum()
        union = np.logical_or(masks[i], masks[i + 1]).sum()
        ious.append(inter / max(union, 1))
    loop = float(np.logical_and(masks[0], masks[-1]).sum() /
                 max(np.logical_or(masks[0], masks[-1]).sum(), 1))
    feet = []
    for m in masks:
        ys = np.nonzero(m.any(axis=1))[0]
        feet.append(int(ys[-1]) if len(ys) else -1)
    foot_ok = [f for f in feet if f >= 0]
    foot_spread = (max(foot_ok) - min(foot_ok)) if len(foot_ok) == len(cells) else -1
    return {"coverage": [round(c, 3) for c in cover], "empty_cells": empty,
            "adjacent_iou": [round(v, 3) for v in ious],
            "adjacent_iou_mean": round(float(np.mean(ious)), 3),
            "loop_closure_iou": round(loop, 3), "foot_spread_px": foot_spread}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--class-dir", required=True, type=Path)
    ap.add_argument("--sheet", required=True, type=Path, help="透明 64 格 sheet")
    ap.add_argument("--cell", type=int, nargs=2, default=(256, 256))
    ap.add_argument("--direction", default="right", choices=["right", "up", "down"],
                    help="朝向(四方向扩展): 各方向资产入 assets/<direction>/, "
                         "manifest(class-assets-v2) 按 directions.<direction> 聚合")
    ap.add_argument("--layout", type=Path,
                    help="外置布局 python 文件(如 swordsman_arpg/layout_arpg.py)")
    ap.add_argument("--batch", type=int,
                    help="--layout 时按每 8 行切片, 与生成时 --batch 一一对应")
    args = ap.parse_args()
    cd, sheet_path, direction = args.class_dir, args.sheet, args.direction

    row_layout = ROW_LAYOUT
    motion_meta: dict = {}
    empty_rows = EMPTY_ROWS
    if args.layout:
        lay = load_layout(args.layout)
        row_layout = lay["ROW_LAYOUT"]
        motion_meta = lay["MOTION_META"]
        empty_rows = lay["EMPTY_ROWS"]
        if args.batch is None:
            raise SystemExit("--layout 需要配合 --batch(每 8 行一锅)")
        lo, hi = (args.batch - 1) * 8, args.batch * 8
        row_layout = row_layout[lo:hi]
        if not row_layout:
            raise SystemExit(f"--batch {args.batch} 超出布局行数")

    img = Image.open(sheet_path).convert("RGBA")
    w, h = img.size
    cw, ch = w // COLS, h // len(row_layout)
    print(f"[src] {sheet_path.name} {w}x{h} cell={cw}x{ch} mode=RGBA(原生透明) "
          f"rows={len(row_layout)}")

    rows: dict[str, list] = {}
    for r, (motion, _desc) in enumerate(row_layout):
        cells = [clean_cell(img.crop((c * cw, r * ch, (c + 1) * cw, (r + 1) * ch)))
                 for c in range(COLS)]
        rows.setdefault(motion, []).extend(cells)  # 同名多行拼接为完整帧序列
    rows = apply_row_fixes(cd, rows, cw, direction, row_layout=row_layout)

    # 尾部空帧裁剪(短动作 hit_light=3帧 等按 prompt 留空尾): 与 qc empty 同标准(覆盖<2%)
    def trim_trailing(frames: list) -> list:
        last = -1
        for i, f in enumerate(frames):
            a = np.asarray(f)[..., 3]
            if (a > 128).mean() > 0.02:
                last = i
        return frames[:last + 1] if last >= 0 else frames[:1]

    # 行条拼图(透明底贴深灰底便于目检; 补行替换后帧高可不同, 统一缩到主行高)
    preview = Image.new("RGB", (COLS * cw, len(row_layout) * (ch + 4)), (24, 26, 30))
    prefix: dict = {}
    for r, (motion, _desc) in enumerate(row_layout):
        # 目检行条: 多行动作按行序前缀切片展示, 单行动作直接取前 8 格
        prefix[motion] = prefix.get(motion, 0) + 1
        idx = prefix[motion]
        total = sum(1 for m2, _d2 in row_layout if m2 == motion)
        seg = rows[motion][(idx - 1) * COLS: idx * COLS] if total > 1 else rows[motion][:COLS]
        for c in range(COLS):
            cell = seg[c]
            if cell.height != ch:
                s = ch / cell.height
                cell = cell.resize((max(1, round(cell.width * s)), ch), Image.LANCZOS)
            preview.paste(cell, (c * cw, r * (ch + 4)), cell)
    tag = sheet_path.stem
    preview_path = sheet_path.parent / f"transparent_rows_{tag}.png"
    preview.save(preview_path, optimize=True)

    manifest = {"schema": "class-assets-v2", "class": cd.name, "directions": {}}
    mp = cd / "assets" / "manifest.json"
    if mp.exists():
        old = json.loads(mp.read_text(encoding="utf-8"))
        if isinstance(old.get("directions"), dict):
            manifest["directions"] = old["directions"]
        elif old.get("motions"):  # v1 扁平结构一次性迁移为 directions.right
            manifest["directions"]["right"] = {
                "source_sheet": old.get("source_sheet", ""),
                "pipeline": old.get("pipeline", "transparent-native"),
                "motions": old["motions"],
            }
    out_dir = cd / "assets" / direction
    out_dir.mkdir(parents=True, exist_ok=True)
    # 多锅累积: 同 direction 已有 motions 则 update, 不覆盖此前各锅动作
    d_entry = manifest["directions"].setdefault(direction, {
        "source_sheets": [], "pipeline": "transparent-native", "motions": {},
    })
    d_entry.setdefault("motions", {})
    if sheet_path.name not in d_entry.setdefault("source_sheets", []):
        d_entry["source_sheets"].append(sheet_path.name)
    d_entry["source_sheet"] = sheet_path.name  # 兼容旧字段(取最后一锅)

    for motion, _desc in row_layout:
        if motion in empty_rows:
            continue
        frames = trim_trailing(rows[motion])
        qc = qc_row(frames)
        print(f"[qc] {motion}({len(frames)}帧): mean_iou={qc['adjacent_iou_mean']} "
              f"loop={qc['loop_closure_iou']} foot_spread={qc['foot_spread_px']} "
              f"empty={qc['empty_cells']}")
        if qc["empty_cells"]:
            print(f"[warn] {motion} 有空格, 仍导出但需人工复核")
        aligned = align_frames(frames, *args.cell)
        cw2, ch2 = aligned[0].size
        sheet = Image.new("RGBA", (cw2 * len(aligned), ch2), (0, 0, 0, 0))
        for i, f in enumerate(aligned):
            sheet.paste(f, (i * cw2, 0), f)
        out = out_dir / f"{motion}.png"
        sheet.save(out, optimize=True)
        meta = motion_meta.get(motion, {})
        fps = meta.get("fps", 11 if motion in ("walk", "run") else (6 if motion == "idle" else 8))
        loop = meta.get("loop", motion in ("walk", "idle", "run"))
        d_entry["motions"][motion] = {
            "sheet": out.name, "cols": len(aligned), "frames": len(aligned),
            "cell": [cw2, ch2], "fps": fps, "loop": loop,
        }

    (cd / "assets" / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    (sheet_path.parent / f"transparent_qc_{tag}.json").write_text(
        json.dumps({m: qc_row(trim_trailing(rows[m])) for m, _d in row_layout
                    if m not in empty_rows},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[done] assets/{direction}/ → manifest.json(directions.{direction}, "
          f"motions 累积共 {len(d_entry['motions'])} 个动作)  行条预览: {preview_path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
