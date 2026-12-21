#!/usr/bin/env python3
"""Rough PIL rendering of a schematic dump for visual sanity checks."""
import json, sys
from PIL import Image, ImageDraw, ImageFont

DUMP = sys.argv[1] if len(sys.argv) > 1 else r'D:\work\shannon\ncuc\sch\pb8r\pb8r_after_dump.json'
OUT = sys.argv[2] if len(sys.argv) > 2 else r'D:\work\shannon\ncuc\sch\pb8r\pb8r_after.png'
d = json.load(open(DUMP))
shapes = d['shapes']; insts = d['instances']

xs=[]; ys=[]
for s in shapes:
    bb = s.get('bbox')
    if bb: xs += [bb[0],bb[2]]; ys += [bb[1],bb[3]]
for i in insts:
    bb=i['bbox']; xs += [bb[0],bb[2]]; ys += [bb[1],bb[3]]
x0,x1 = min(xs)-2, max(xs)+2
y0,y1 = min(ys)-2, max(ys)+2
W = 2400
H = int(W * (y1-y0)/(x1-x0))
S = W/(x1-x0)
def P(x,y): return ((x-x0)*S, (y1-y)*S)

img = Image.new('RGB',(W,H),'white')
dr = ImageDraw.Draw(img)
try:
    font = ImageFont.truetype(r'C:\Windows\Fonts\arial.ttf', 13)
    fontbig = ImageFont.truetype(r'C:\Windows\Fonts\arialbd.ttf', 18)
    fonttin = ImageFont.truetype(r'C:\Windows\Fonts\arial.ttf', 10)
except Exception:
    font = fontbig = fonttin = ImageFont.load_default()

def line(pts, fill, width=1):
    dr.line([P(*p) for p in pts], fill=fill, width=width)

# boxes first
for s in shapes:
    if s['objType']=='line' and s['layer']=='annotate':
        line(s['points'], (0,90,200), 2)
# wires
for s in shapes:
    if s['objType']=='line' and s['layer']=='wire':
        line(s['points'], (170,0,0), 1)
# ellipses / rects
for s in shapes:
    if s['objType'] in ('ellipse','rect'):
        bb=s['bbox']
        p1=P(bb[0],bb[3]); p2=P(bb[2],bb[1])
        dr.ellipse([p1,p2], outline=(0,140,0), width=1) if s['objType']=='ellipse' else dr.rectangle([p1,p2], outline=(0,140,0))
# instances
for i in insts:
    bb=i['bbox']; p1=P(bb[0],bb[3]); p2=P(bb[2],bb[1])
    dr.rectangle([p1,p2], outline=(120,120,120), width=1)
    dr.text((p1[0], p2[1]+1), i['name'], fill=(120,120,120), font=fonttin)
# labels
for s in shapes:
    if s['objType']=='label':
        x,y = s['xy']; px,py = P(x,y)
        txt = str(s.get('label'))
        col = (0,120,0) if s['layer']=='annotate' else (0,0,0)
        f = fontbig if s.get('height',0)>=0.2 else font
        dr.text((px, py), txt, fill=col, font=f)
img.save(OUT)
print('wrote', OUT, img.size, 'scale', S)
