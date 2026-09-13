#!/usr/bin/env python3
"""喫茶モカ 座席合成テスト

背景 → キャラ立ち絵(透過PNG) → オクルーダー(テーブル手前板) の3層を
DOM合成と同じ順序で重ね、確認用の合成画像を書き出す。

使い方:
  # 基本(scaleを直接指定)
  python composite_seat.py --char seated.png --scale 0.45 --out result.png

  # 白背景の生成画像を自動で切り抜いてから合成
  python composite_seat.py --char raw_gen.png --key-white --scale 0.45 --out result.png

  # 手の位置を天板に合わせて自動フィット
  #   --hand-y は「キャラ画像内で手が写っているY座標(px)」
  python composite_seat.py --char seated.png --hand-y 690 --out result.png

  # スケール比較シートを出す
  python composite_seat.py --char seated.png --sweep 0.35,0.40,0.45,0.50,0.55 --out sheet.png
"""
import argparse, json, os, sys
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))

# ---- cafe-bg.png (1280x720) の実測値 : seatSlots.json と一致させること ----
BG_PATH   = "cafe-bg.png"
OCC_PATH  = "table_occluder.png"
OCC_POS   = (457, 546)          # オクルーダーを貼る左上座標
SEAT_X    = 760                 # 椅子の中心X(手前中央テーブルの奥の椅子)
SEAT_Y    = 480                 # 椅子の座面Y
HAND_TARGET_Y = 517             # 天板の奥端 = 手を置く高さ(seatSlots.json v3準拠)
CHAIR_RAIL_TOP_Y = 336          # 椅子の背もたれ上端。頭頂はここより上に来るのが自然


def key_white(im, thresh=238, feather=1):
    """白背景を透過にする。友人絵(friend.png)等と同じ切り抜き方針。"""
    im = im.convert("RGBA")
    px = im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if r >= thresh and g >= thresh and b >= thresh:
                px[x, y] = (r, g, b, 0)
    return im


def load_layers(bgdir):
    bg  = Image.open(os.path.join(bgdir, BG_PATH)).convert("RGBA")
    occ = Image.open(os.path.join(bgdir, OCC_PATH)).convert("RGBA")
    return bg, occ


def compose(bg, occ, char, scale, seat_x=SEAT_X, seat_y=SEAT_Y,
            char_anchor_x=None, char_anchor_y=None, debug=False):
    """char_anchor_* はキャラ画像内の基準点(未指定なら中央下寄りを腰とみなす)"""
    if char_anchor_x is None:
        char_anchor_x = char.width // 2
    if char_anchor_y is None:
        char_anchor_y = int(char.height * 0.58)   # おおよそ腰

    w = max(1, int(char.width * scale))
    h = max(1, int(char.height * scale))
    c = char.resize((w, h), Image.LANCZOS)

    x = int(seat_x - char_anchor_x * scale)
    y = int(seat_y - char_anchor_y * scale)

    out = bg.copy()
    out.alpha_composite(c, dest=(x, y))          # 2層目: キャラ
    out.alpha_composite(occ, dest=OCC_POS)       # 3層目: オクルーダー(最前面)

    if debug:
        d = ImageDraw.Draw(out)
        d.line([(462, 552), (700, 489)], fill=(0, 255, 0), width=1)   # 天板 奥左辺
        d.line([(700, 489), (925, 550)], fill=(0, 255, 0), width=1)   # 天板 奥右辺
        d.line([(400, HAND_TARGET_Y), (1000, HAND_TARGET_Y)], fill=(0, 200, 255), width=1)
        d.line([(600, CHAIR_RAIL_TOP_Y), (900, CHAIR_RAIL_TOP_Y)], fill=(255, 0, 255), width=1)
        d.text((12, 12), f"scale={scale:.3f}  charTop=({x},{y})", fill=(255, 255, 0))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--char", required=True, help="キャラ立ち絵PNG")
    ap.add_argument("--bgdir", default=".", help="cafe-bg.png と table_occluder.png のあるフォルダ")
    ap.add_argument("--scale", type=float, default=0.45)
    ap.add_argument("--hand-y", type=float, default=None,
                    help="キャラ画像内での手のY座標。指定するとscaleを自動算出")
    ap.add_argument("--hand-anchor-y", type=float, default=None,
                    help="--hand-y と併用。キャラ画像内の腰Y(未指定なら高さの58%%)")
    ap.add_argument("--key-white", action="store_true", help="白背景を透過化してから合成")
    ap.add_argument("--seat-x", type=int, default=SEAT_X)
    ap.add_argument("--seat-y", type=int, default=SEAT_Y)
    ap.add_argument("--sweep", default=None, help="カンマ区切りのscale一覧で比較シートを出力")
    ap.add_argument("--debug", action="store_true", help="基準線を描画")
    ap.add_argument("--out", default="composite.png")
    a = ap.parse_args()

    bg, occ = load_layers(a.bgdir)
    char = Image.open(a.char)
    if a.key_white:
        char = key_white(char)
    else:
        char = char.convert("RGBA")

    anchor_y = a.hand_anchor_y if a.hand_anchor_y is not None else char.height * 0.58

    if a.sweep:
        scales = [float(s) for s in a.sweep.split(",")]
        frames = [compose(bg, occ, char, s, a.seat_x, a.seat_y,
                          char_anchor_y=anchor_y, debug=True).convert("RGB")
                  for s in scales]
        W, H = frames[0].size
        sheet = Image.new("RGB", (W, H * len(frames)))
        for i, f in enumerate(frames):
            sheet.paste(f, (0, i * H))
        sheet.save(a.out)
        print("wrote sweep sheet:", a.out, sheet.size)
        return

    scale = a.scale
    if a.hand_y is not None:
        # 手が HAND_TARGET_Y に来るように scale を解く
        #   seat_y - anchor_y*s + hand_y*s = HAND_TARGET_Y
        denom = (a.hand_y - anchor_y)
        if abs(denom) < 1e-6:
            sys.exit("--hand-y が腰の基準と同じ高さです。--hand-anchor-y を指定してください")
        scale = (HAND_TARGET_Y - a.seat_y) / denom
        print(f"auto-fit scale = {scale:.4f}")

    out = compose(bg, occ, char, scale, a.seat_x, a.seat_y,
                  char_anchor_y=anchor_y, debug=a.debug)
    out.convert("RGB").save(a.out)
    print("wrote:", a.out, f"scale={scale:.4f}")


if __name__ == "__main__":
    main()
