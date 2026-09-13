#!/usr/bin/env python3
"""キャラ立ち絵を背景の光になじませる (合成前のグレーディング)

やっていること:
  1. ホワイトバランス   背景の環境光の色比へ寄せる(強度可変)
  2. 彩度調整           塗りの派手さを落として背景の彩度帯に合わせる
  3. 方向光             太陽側(既定=右)を明るく暖かく、反対側を暗く
  4. 接地側の落ち込み   テーブルに近い下側をわずかに暗く(AO代わり)
  5. リムライト         太陽側の輪郭に暖色の縁光
  6. エッジのなじませ   アルファを軽くぼかして切り抜き線を和らげる

使い方:
  python blend_char.py --char seated_cut.png --bg bg_gen.png --out seated_blended.png
  python blend_char.py ... --wb 0.55 --sat 0.80 --dir 0.18 --rim 0.55
"""
import argparse
import numpy as np
from PIL import Image, ImageFilter


def sample_light(bg, box):
    x0, y0, x1, y1 = box
    p = np.asarray(bg.convert("RGB")).astype(float)[y0:y1, x0:x1]
    return p.reshape(-1, 3).mean(axis=0)


def normalize(c):
    return c / max(c.mean(), 1e-6)


def blend(char, ambient, sun_rgb, wb=0.55, sat=0.80, dirstr=0.18,
          rim=0.55, ao=0.12, feather=1.2, sun_side="right", gain=1.0,
          shadow_wb=0.35):
    rgba = np.asarray(char.convert("RGBA")).astype(float) / 255.0
    rgb, a = rgba[..., :3], rgba[..., 3:4]
    H, W = rgb.shape[:2]

    # --- 1. ホワイトバランス (スプリットトーン) -------------------------------
    # 環境光の色比へ寄せる。暗部ほど強くかけ、明部は色を残す。
    # こうしないと青い服が一様にオリーブ色へ転んでしまう。
    ratio = normalize(ambient)
    ratio = ratio / ratio.max()               # 明るさは変えず色味だけ
    lum0 = (rgb * [0.2126, 0.7152, 0.0722]).sum(axis=2, keepdims=True)
    # 明るいピクセルは wb を弱く、暗いピクセルは shadow_wb を足して強く
    w = wb * (1.0 - lum0) + (wb - shadow_wb) * lum0
    w = np.clip(w, 0.0, 1.0)
    wb_rgb = rgb * (1.0 - w + w * ratio)
    wb_rgb = wb_rgb * gain

    # --- 2. 彩度 -------------------------------------------------------------
    lum = (wb_rgb * [0.2126, 0.7152, 0.0722]).sum(axis=2, keepdims=True)
    sat_rgb = lum + (wb_rgb - lum) * sat

    # --- 3. 方向光 -----------------------------------------------------------
    gx = np.linspace(0.0, 1.0, W)[None, :, None]
    if sun_side == "left":
        gx = 1.0 - gx
    sun_tint = normalize(sun_rgb)
    sun_tint = sun_tint / sun_tint.max()
    # 太陽側 +dirstr、反対側 -dirstr
    lit = sat_rgb * (1.0 + dirstr * (2.0 * gx - 1.0))
    # 太陽側ほど暖色を混ぜる
    lit = lit * (1.0 - dirstr * gx) + lit * sun_tint * (dirstr * gx) * 2.0

    # --- 4. 接地側の落ち込み (AO) --------------------------------------------
    gy = np.linspace(0.0, 1.0, H)[:, None, None]
    lit = lit * (1.0 - ao * gy ** 2)

    # --- 5. リムライト -------------------------------------------------------
    out_rgb = lit
    if rim > 0:
        am = Image.fromarray((a[..., 0] * 255).astype(np.uint8))
        inner = am.filter(ImageFilter.MinFilter(5))          # 収縮
        edge = np.asarray(am).astype(float) - np.asarray(inner).astype(float)
        edge = np.clip(edge / 255.0, 0, 1)
        edge = np.asarray(
            Image.fromarray((edge * 255).astype(np.uint8)).filter(
                ImageFilter.GaussianBlur(1.6))).astype(float) / 255.0
        edge = edge[..., None] * gx                          # 太陽側だけ
        out_rgb = out_rgb + edge * sun_tint * rim

    out_rgb = np.clip(out_rgb, 0, 1)

    # --- 6. エッジのなじませ -------------------------------------------------
    if feather > 0:
        am = Image.fromarray((a[..., 0] * 255).astype(np.uint8))
        a = np.asarray(am.filter(ImageFilter.GaussianBlur(feather))
                       ).astype(float)[..., None] / 255.0

    out = np.concatenate([out_rgb, a], axis=2)
    return Image.fromarray((out * 255).astype(np.uint8), "RGBA")


def contact_shadow(size, cx, cy, rx, ry, strength=0.45, blur=14):
    """テーブル面に落とす接地影 (乗算用のアルファマスク)"""
    m = Image.new("L", size, 0)
    from PIL import ImageDraw
    ImageDraw.Draw(m).ellipse([cx - rx, cy - ry, cx + rx, cy + ry],
                              fill=int(255 * strength))
    return m.filter(ImageFilter.GaussianBlur(blur))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--char", required=True)
    ap.add_argument("--bg", required=True)
    ap.add_argument("--out", default="seated_blended.png")
    ap.add_argument("--amb-box", default="430,380,700,600",
                    help="背景から環境光を測る矩形 x0,y0,x1,y1")
    ap.add_argument("--sun-box", default="1050,300,1180,420")
    ap.add_argument("--wb", type=float, default=0.55)
    ap.add_argument("--sat", type=float, default=0.80)
    ap.add_argument("--dir", dest="dirstr", type=float, default=0.18)
    ap.add_argument("--rim", type=float, default=0.55)
    ap.add_argument("--ao", type=float, default=0.12)
    ap.add_argument("--feather", type=float, default=1.2)
    ap.add_argument("--sun-side", default="right", choices=["right", "left"])
    ap.add_argument("--gain", type=float, default=1.0)
    ap.add_argument("--shadow-wb", type=float, default=0.35)
    a = ap.parse_args()

    bg = Image.open(a.bg)
    amb = sample_light(bg, tuple(int(v) for v in a.amb_box.split(",")))
    sun = sample_light(bg, tuple(int(v) for v in a.sun_box.split(",")))
    char = Image.open(a.char)

    out = blend(char, amb, sun, a.wb, a.sat, a.dirstr, a.rim, a.ao,
                a.feather, a.sun_side, a.gain, a.shadow_wb)
    out.save(a.out)
    print("wrote", a.out, out.size)
    print(f"  ambient RGB {amb.round(1)}  sun RGB {sun.round(1)}")


if __name__ == "__main__":
    main()
