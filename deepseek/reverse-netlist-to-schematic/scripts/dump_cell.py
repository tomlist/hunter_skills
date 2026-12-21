#!/usr/bin/env python3
"""Dump a schematic view to JSON for rendering / review.

Usage: dump_cell.py <cell> <out.json> [lib] [view]
Requires SkillBridge (run on the server).
"""
import json
import os
import sys

CELL = sys.argv[1]
OUT = sys.argv[2]
LIB = sys.argv[3] if len(sys.argv) > 3 else "test"
VIEW = sys.argv[4] if len(sys.argv) > 4 else "schematic"

SB = os.environ.get("SKILLBRIDGE_HOME", "/home/hunter/work/ncuc/skillbridge")
sys.path.insert(0, SB)
from skillbridge import Workspace

ws = Workspace.open()
cv = ws.db.open_cell_view_by_type(LIB, CELL, VIEW, VIEW, "r")
insts = []
for i in cv.instances:
    insts.append(dict(name=str(i.name), cell=str(i.cell_name),
                      lib=str(i.lib_name),
                      xy=[float(v) for v in i.xy], orient=str(i.orient),
                      bbox=[float(v) for pt in i.b_box for v in pt]))
shapes = []
for s in cv.shapes:
    d = dict(objType=str(s.obj_type), layer=str(s.layer_name),
             purpose=str(s.purpose))
    try:
        d["bbox"] = [float(v) for pt in s.b_box for v in pt]
    except Exception:
        pass
    try:
        if s.obj_type in ("line", "polygon", "path"):
            d["points"] = [[float(x), float(y)] for x, y in s.points]
        elif s.obj_type == "label":
            d["label"] = str(s.the_label)
            d["xy"] = [float(v) for v in s.xy]
            d["height"] = float(s.height)
            d["justify"] = str(s.justify)
    except Exception as e:
        d["err"] = str(e)
    shapes.append(d)
json.dump(dict(instances=insts, shapes=shapes), open(OUT, "w"), indent=1)
print("wrote", OUT, "inst", len(insts), "shapes", len(shapes))
ws.db.close(cv)
