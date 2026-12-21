#!/usr/bin/env python3
"""Read-only verification of a generated cell against cell_model.py (E, see schematic_rules)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cell_model as M

G = 0.0625


def off(v):
    return abs(float(v) / G - round(float(v) / G)) > 1e-6


def inherent_warnings_ok(markers):
    left = list(getattr(M, "INHERENT_WARN", []))
    pts = []
    for m in (markers or []):
        bb = m.b_box
        pts.append(((float(bb[0][0]) + float(bb[1][0])) / 2,
                    (float(bb[0][1]) + float(bb[1][1])) / 2))
    if len(pts) != len(left):
        return False
    for px, py in pts:
        hit = None
        for e in left:
            if abs(px - e[0]) < 0.05 and abs(py - e[1]) < 0.05:
                hit = e
                break
        if hit is None:
            return False
        left.remove(hit)
    return True


def main():
    sb = os.environ.get("SKILLBRIDGE_HOME",
                        "/home/hunter/work/ncuc/skillbridge")
    sys.path.insert(0, sb)
    from skillbridge import Workspace

    ws = Workspace.open()
    fails = 0

    cv = ws.db.open_cell_view_by_type(M.LIB, M.CELL, "schematic",
                                      "schematic", "r")
    check = ws.sch.check(cv)
    print("CHECK:", check, flush=True)
    print("MARKERS:", [m.b_box for m in (cv.markers or [])], flush=True)
    inh = inherent_warnings_ok(cv.markers)
    print("INHERENT WARNINGS:", inh, flush=True)
    if check[0] != 0 or (check[1] != 0 and not inh):
        fails += 1
        print("FAIL schCheck (unexpected warnings)", flush=True)

    terms = sorted((str(t.name), str(t.direction))
                   for t in (cv.terminals or []))
    print("TERMINALS:", terms, flush=True)
    if terms != sorted(M.PORTS):
        fails += 1
        print("FAIL terminals (name/direction)", flush=True)

    insts = {str(i.name): i for i in cv.instances
             if str(i.cell_name) != "iopin"}
    for d in M.DEV:
        i = insts.get(d["name"])
        got = None
        if i is not None:
            got = (str(i.cell_name), float(i.w), float(i.l), str(i.m),
                   str(getattr(i, "model", "")))
        want = (d["master"], d["w"], d["l"], str(d["m"]), d["master"])
        if got != want:
            fails += 1
            print("FAIL inst %-8s got=%s want=%s"
                  % (d["name"], got, want), flush=True)
    if M.X0 is not None:
        i = insts.get(M.X0["name"])
        got = None
        if i is not None:
            got = (str(i.cell_name), float(i.w), float(i.l), str(i.m))
        want = (M.X0["master"], M.X0["w"], M.X0["l"], str(M.X0["m"]))
        if got != want:
            fails += 1
            print("FAIL inst %-8s got=%s want=%s"
                  % (M.X0["name"], got, want), flush=True)
    print("INSTANCES:", len(insts), flush=True)

    actual = {}
    for n in cv.nets:
        actual[str(n.name)] = set()
        for it in (n.inst_terms or []):
            try:
                if str(it.inst.cell_name) == "iopin":
                    continue
                actual[str(n.name)].add((str(it.inst.name), str(it.name)))
            except Exception:
                pass
    EXPECT = {}
    for d in M.DEV:
        for net, pin in ((d["d"], "D"), (d["g"], "G"),
                         (d["s"], "S"), (d["b"], "B")):
            EXPECT.setdefault(net, set()).add((d["name"], pin))
    if M.X0 is not None:
        for net, pin in ((M.X0["d"], "PLUS"), (M.X0["g"], "MINUS"),
                         (M.X0["s"], "B")):
            EXPECT.setdefault(net, set()).add((M.X0["name"], pin))
    net_fails = 0
    for net in sorted(set(EXPECT) | set(actual)):
        if EXPECT.get(net, set()) != actual.get(net, set()):
            net_fails += 1
            print("FAIL net %-6s missing=%s extra=%s" % (
                net, sorted(EXPECT.get(net, set()) - actual.get(net, set())),
                sorted(actual.get(net, set()) - EXPECT.get(net, set()))),
                flush=True)
    fails += net_fails
    print("NETS:", len(actual), flush=True)
    print("NET CHECK:", "PASS" if net_fails == 0 else "FAIL", flush=True)

    bad = []
    for i in cv.instances:
        if off(i.xy[0]) or off(i.xy[1]):
            bad.append(("inst", str(i.name), list(i.xy)))
    for s in cv.shapes:
        try:
            if str(s.obj_type) in ("line", "path"):
                for p in s.points:
                    if off(p[0]) or off(p[1]):
                        bad.append(("line", list(p)))
            elif str(s.obj_type) == "label":
                if off(s.xy[0]) or off(s.xy[1]):
                    bad.append(("label", str(s.the_label), list(s.xy)))
            elif str(s.obj_type) == "ellipse":
                bb = s.b_box
                cx = (float(bb[0][0]) + float(bb[1][0])) / 2
                cy = (float(bb[0][1]) + float(bb[1][1])) / 2
                if off(cx) or off(cy):
                    bad.append(("dot", cx, cy))
        except Exception:
            pass
    print("GRID schematic off-grid:", len(bad), bad[:8], flush=True)
    if bad:
        fails += 1
    print("SHAPES:", len(cv.shapes), flush=True)
    ws.db.close(cv)

    sym = ws.db.open_cell_view_by_type(M.LIB, M.CELL, "symbol",
                                       "schematicSymbol", "r")
    sterms = sorted((str(t.name), str(t.direction))
                    for t in (sym.terminals or []))
    print("SYMBOL TERMINALS:", sterms, flush=True)
    if sterms != sorted(M.PORTS):
        fails += 1
        print("FAIL symbol terminals", flush=True)
    pinbad = []
    for s in sym.shapes:
        if str(s.obj_type) == "rect" and str(s.layer_name) == "pin":
            bb = s.b_box
            cx = (float(bb[0][0]) + float(bb[1][0])) / 2
            cy = (float(bb[0][1]) + float(bb[1][1])) / 2
            if off(cx) or off(cy):
                pinbad.append((cx, cy))
    print("SYMBOL pin centers off-grid:", len(pinbad), pinbad[:8], flush=True)
    if pinbad:
        fails += 1
    ws.db.close(sym)

    print("RESULT:", "PASS" if fails == 0 else "FAIL (%d)" % fails,
          flush=True)
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
