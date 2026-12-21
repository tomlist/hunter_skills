#!/usr/bin/env python3
"""Crop render of a schematic dump: python render_crop.py dump out x1 y1 x2 y2 [px]"""
import json, sys
from PIL import Image, ImageDraw, ImageFont

DUMP, OUT = sys.argv[1], sys.argv[2]
x0, y0, x1, y1 = map(float, sys.argv[3:7])
W = int(sys.argv[7]) if len(sys.argv) > 7 else 1800
d = json.load(open(DUMP))
shapes, insts = d['shapes'], d['instances']

S = W / (x1 - x0)
H = int((y1 - y0) * S)
img = Image.new('RGB', (W, H), 'white')
dr = ImageDraw.Draw(img)


def P(x, y):
    return ((x - x0) * S, (y1 - y) * S)


try:
    font = ImageFont.truetype(r'C:\Windows\Fonts\arial.ttf', max(10, int(S * 0.12)))
    fontbig = ImageFont.truetype(r'C:\Windows\Fonts\arialbd.ttf', max(12, int(S * 0.2)))
    fonttin = ImageFont.truetype(r'C:\Windows\Fonts\arial.ttf', max(8, int(S * 0.08)))
except Exception:
    font = fontbig = fonttin = ImageFont.load_default()

for s in shapes:
    bb = s.get('bbox')
    if not bb:
        continue
    if bb[2] < x0 - 2 or bb[0] > x1 + 2 or bb[3] < y0 - 2 or bb[1] > y1 + 2:
        continue
    if s['objType'] == 'line':
        pts = [P(*p) for p in s['points']]
        dr.line(pts, fill=(0, 90, 200) if s['layer'] == 'annotate' else (180, 0, 0),
                width=3 if s['layer'] == 'annotate' else 2)
    elif s['objType'] in ('ellipse', 'rect'):
        p1 = P(bb[0], bb[3]); p2 = P(bb[2], bb[1])
        if s['objType'] == 'ellipse':
            dr.ellipse([p1, p2], outline=(0, 150, 0), width=2)
        else:
            dr.rectangle([p1, p2], outline=(0, 150, 0), width=1)
for i in insts:
    bb = i['bbox']
    if bb[2] < x0 or bb[0] > x1 or bb[3] < y0 or bb[1] > y1:
        continue
    p1 = P(bb[0], bb[3]); p2 = P(bb[2], bb[1])
    dr.rectangle([p1, p2], outline=(150, 150, 150), width=1)
    dr.text((p1[0], p2[1] + 1), i['name'], fill=(120, 120, 120), font=fonttin)
for s in shapes:
    if s['objType'] != 'label':
        continue
    xy = s.get('xy')
    if not xy:
        continue
    x, y = xy
    if not (x0 - 2 <= x <= x1 + 2 and y0 - 2 <= y <= y1 + 2):
        continue
    px, py = P(x, y)
    txt = str(s.get('label'))
    col = (0, 130, 0) if s['layer'] == 'annotate' else (0, 0, 0)
    f = fontbig if s.get('height', 0) >= 0.2 else font
    just = str(s.get('justify', 'lowerLeft'))
    if 'Right' in just:
        w = dr.textlength(txt, font=f)
        px -= w
    if 'upper' in just.lower():
        py -= f.size if hasattr(f, 'size') else 10
    dr.text((px, py), txt, fill=col, font=f)

img.save(OUT)
print('wrote', OUT, img.size)
