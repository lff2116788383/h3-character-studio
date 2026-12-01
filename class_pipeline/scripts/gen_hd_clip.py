# -*- coding: utf-8 -*-
"""B 混合路线: 特写动作高清直出——单动作一张 2行×4格 sheet(单格 384×384, 脸部细节 ×4)。

用法:
  python gen_hd_clip.py --motion attack1            # 单动作
  python gen_hd_clip.py --motion attack1 --version 2 # 抽卡
产物: swordsman_arpg/sheets/hd_<motion>_v<n>.png (1536x768 真 RGBA)
先探针: API 若拒绝 1536x768 尺寸档, 改 SIZE 回退并重新评估切格。
"""
import argparse
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from gpt_client import generate_img2img  # noqa: E402

SIZE = "1536x768"  # 2行×4列方形格; 1536x1536 上限内的 2:1 档, 探针确认
COLS, ROWS = 4, 2

LAYOUT = Path(__file__).resolve().parent.parent / "swordsman_arpg" / "layout_arpg.py"
_spec = importlib.util.spec_from_file_location("arpg_layout", LAYOUT)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
ROW_LAYOUT = dict(_mod.ROW_LAYOUT)  # motion -> 8格描述(多行同名取拼接后的整段)
MOTION_DESC = {}
for m, desc in _mod.ROW_LAYOUT:
    MOTION_DESC[m] = (MOTION_DESC.get(m, "") + "；" + desc).strip("；")
IDENTITY = _mod.IDENTITY_ARPG
FACING = _mod.FACING_TEXT_ARPG["right"]

HEAD = (
    "游戏 sprite 动作帧表，一张图内 2行×4列共8个等大方格紧密排列无缝隙无间隙"
    "（每格约384×384大幅面），每格一个完整全身角色，第1行从左到右为第1-4帧，"
    "第2行从左到右为第5-8帧，背景完全透明（alpha 全 0），"
    "严禁品红色、严禁棋盘格纹理、严禁任何背景元素、无格线无文字无标号无阴影无地面。"
    "角色与画风严格同参考图：{identity}"
    "所有格子角色同比例同脚底水平线，细节饱满清晰（脸部五官清楚可读），"
    "每个角色姿态保持横向紧凑，含剑与特效在内的整体横向宽度不超过画面宽度的四分之一，"
    "相邻角色之间保留明显的透明空白间隔互不接触，"
    "面朝画面右侧的正面三四分之三视角。动作（8帧顺序）：{poses}"
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--class-dir", type=Path,
                    default=Path(__file__).resolve().parent.parent / "swordsman_arpg")
    ap.add_argument("--motion", required=True, help="特写动作名(须在 layout ROW_LAYOUT 中)")
    ap.add_argument("--portrait", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--version", type=int, default=1)
    args = ap.parse_args()

    cd = args.class_dir
    if args.motion not in MOTION_DESC:
        raise SystemExit(f"未知动作 {args.motion}; 可用: {', '.join(sorted(MOTION_DESC))}")
    portrait = args.portrait or cd / "portraits" / "lihui_ponytail.jpg"
    out = args.out or cd / "sheets" / f"hd_{args.motion}_v{args.version}.png"
    for ref in (portrait, cd / "masters" / "walk_master.png", cd / "masters" / "attack_master.png"):
        if not ref.exists():
            raise SystemExit(f"缺少参考图: {ref}")

    prompt = HEAD.format(identity=IDENTITY, poses=MOTION_DESC[args.motion])
    generate_img2img(prompt, [portrait, cd / "masters" / "walk_master.png",
                              cd / "masters" / "attack_master.png"],
                     out, size=SIZE, transparent=True)
    print(f"[done] {out}\n[prompt 长度] {len(prompt)} 字")
    print(f"[next] python build_hd_clip.py --motion {args.motion}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
