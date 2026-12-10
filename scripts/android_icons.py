#!/usr/bin/env python3
# Generate a complete, standards-compliant Android launcher icon set (adaptive + legacy)
# so the app shows on every launcher. Usage: android_icons.py <logo.png> <res_dir> <bg_hex>
import sys, os
from PIL import Image, ImageDraw

logo_path, res_dir, bg_hex = sys.argv[1], sys.argv[2], sys.argv[3]
bg_hex = bg_hex.lstrip('#')
bg = tuple(int(bg_hex[i:i+2], 16) for i in (0, 2, 4)) + (255,)
logo = Image.open(logo_path).convert('RGBA')

DENS = {'mdpi': 1, 'hdpi': 1.5, 'xhdpi': 2, 'xxhdpi': 3, 'xxxhdpi': 4}

def fit(img, box):
    w, h = img.size
    s = min(box / w, box / h)
    return img.resize((max(1, round(w * s)), max(1, round(h * s))), Image.LANCZOS)

def centered(canvas_sz, content_box, bg_fill):
    im = Image.new('RGBA', (canvas_sz, canvas_sz), bg_fill)
    lg = fit(logo, content_box)
    im.alpha_composite(lg, ((canvas_sz - lg.size[0]) // 2, (canvas_sz - lg.size[1]) // 2))
    return im

for d, m in DENS.items():
    md = os.path.join(res_dir, 'mipmap-' + d)
    os.makedirs(md, exist_ok=True)
    # legacy square icon (48dp base), logo on solid bg
    sz = round(48 * m)
    sq = centered(sz, round(sz * 0.70), bg)
    sq.save(os.path.join(md, 'ic_launcher.png'))
    # legacy round icon = circular crop of the same
    mask = Image.new('L', (sz, sz), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, sz - 1, sz - 1], fill=255)
    rnd = Image.new('RGBA', (sz, sz), (0, 0, 0, 0))
    rnd.paste(sq, (0, 0), mask)
    rnd.save(os.path.join(md, 'ic_launcher_round.png'))
    # adaptive foreground (108dp canvas), logo kept well within the 66dp safe zone
    fsz = round(108 * m)
    fg = Image.new('RGBA', (fsz, fsz), (0, 0, 0, 0))
    lgf = fit(logo, round(fsz * 0.50))
    fg.alpha_composite(lgf, ((fsz - lgf.size[0]) // 2, (fsz - lgf.size[1]) // 2))
    fg.save(os.path.join(md, 'ic_launcher_foreground.png'))

# adaptive icon xmls (API 26+)
ad = os.path.join(res_dir, 'mipmap-anydpi-v26')
os.makedirs(ad, exist_ok=True)
xml = ('<?xml version="1.0" encoding="utf-8"?>\n'
       '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
       '  <background android:drawable="@color/ic_launcher_background"/>\n'
       '  <foreground android:drawable="@mipmap/ic_launcher_foreground"/>\n'
       '</adaptive-icon>\n')
open(os.path.join(ad, 'ic_launcher.xml'), 'w').write(xml)
open(os.path.join(ad, 'ic_launcher_round.xml'), 'w').write(xml)

# background colour resource (overwrites Capacitor's default file of the same name)
vd = os.path.join(res_dir, 'values')
os.makedirs(vd, exist_ok=True)
open(os.path.join(vd, 'ic_launcher_background.xml'), 'w').write(
    '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
    '  <color name="ic_launcher_background">#%s</color>\n</resources>\n' % bg_hex)
print('Generated icon set in', res_dir, 'bg #' + bg_hex)
