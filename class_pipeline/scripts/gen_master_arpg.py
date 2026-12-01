# -*- coding: utf-8 -*-
"""Step1(ARPG): 透明底母版直出——从定稿立绘生成 walk/attack 两姿态母版。

用法:
  python gen_master_arpg.py --motion walk
  python gen_master_arpg.py --motion attack
产物: swordsman_arpg/masters/<motion>_master.png (真 RGBA 透明底, 1536x1536)
抽卡: 删产物重跑。
"""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from gpt_client import generate_img2img  # noqa: E402

SIZE = "1536x1536"

IDENTITY = (
    "角色与画风严格同参考图：黑色高马尾蓝色发圈、蓝青色交领武袍白色中衣领、"
    "左肩黑色金属肩甲、腰间深蓝宽腰带斜挂黑色长剑鞘(玉色剑柄绿穗)、"
    "两条浅蓝长飘带、黑色布鞋。清晰轮廓 cel shading 厚涂像素颗粒质感，"
    "与参考图同一角色同一画风同一配色。"
)

TAIL = (
    "完整全身无裁切，居中，角色高度约占画布 82%，四周留安全边距。"
    "背景完全透明（alpha 全 0），严禁品红色、严禁棋盘格纹理、严禁任何背景元素，"
    "无地面无投影无文字无边框。"
)

POSES = {
    "walk": (
        "单个游戏 sprite 角色透明底立绘，主动行走接触姿态：右腿前跨脚掌触地、"
        "左腿在后脚尖点地，双臂前后反向自然摆动，身体微前倾向前行进，"
        "马尾与飘带随步伐轻摆，腰间剑鞘保持斜挂。"
    ),
    "attack": (
        "单个游戏 sprite 角色透明底立绘，拔剑挥砍中段攻击姿态：右手持长剑"
        "(银亮剑刃已出鞘)向右前下方全力挥砍至斜下位置，前弓步左腿前跨右腿后蹬，"
        "左手向后展开平衡，马尾与飘带随动势向后扬起，腰间剑鞘仍斜挂。"
    ),
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--class-dir", type=Path,
                    default=Path(__file__).resolve().parent.parent / "swordsman_arpg")
    ap.add_argument("--motion", choices=list(POSES), required=True)
    ap.add_argument("--portrait", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()

    cd = args.class_dir
    portrait = args.portrait or cd / "portraits" / "lihui_ponytail.jpg"
    out = args.out or cd / "masters" / f"{args.motion}_master.png"
    if not portrait.exists():
        raise SystemExit(f"缺少参考图: {portrait}")

    prompt = f"{POSES[args.motion]}{IDENTITY}{TAIL}"
    generate_img2img(prompt, [portrait], out, size=SIZE, transparent=True)
    print(f"[done] {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
