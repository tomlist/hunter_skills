#!/usr/bin/env python3
"""Build a plan, then generate symbol + schematic in Virtuoso (rules: schematic_rules).

Run `--plan-only` locally first: it writes <CELL>_plan.json and asserts the
0.0625 grid without touching Virtuoso.  Then run on the server (needs
SkillBridge) to create the views, verify, and save only if everything passes.

Cell-specific data lives in cell_model.py.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cell_model as M

GRID = 0.0625
LEAF_PITCH = 2.375
TRACK_PITCH = 0.4375
FAN_G, FAN_D, FAN_B, FAN_S = -0.4375, 0.625, 0.875, 1.25
NET_H = 0.0625

BYNAME = M.BYNAME


def snap(v):
    return round(round(float(v) / GRID) * GRID, 6)


def numstr(v):
    return "%.6g" % float(v)


def is_p(d):
    return M.is_p(d)


def is_n(d):
    return M.is_n(d)


# ------------------------------------------------------------ bus mode
def add_module_bus(plan, names, ox, oy, title, desc):
    """Bus mode (<= N source MOS): local buses, direct ties, label rest."""
    devs = [BYNAME[n] for n in names]
    pdev = [d for d in devs if is_p(d)]
    ndev = [d for d in devs if is_n(d)]

    def term_map(ds):
        m = {}
        for d in ds:
            for pin, net in (("G", d["g"]), ("D", d["d"]),
                             ("B", d["b"]), ("S", d["s"])):
                m.setdefault(net, []).append((d, pin))
        return m

    pcol = {d["name"]: i for i, d in enumerate(pdev)}
    ncol = {d["name"]: i for i, d in enumerate(ndev)}
    pterm, nterm = term_map(pdev), term_map(ndev)
    total = {}
    for m in (pterm, nterm):
        for net, ts in m.items():
            total.setdefault(net, []).extend(ts)
    direct = {}
    for net in pterm:
        if net in M.POWER or len(total.get(net, [])) < 2:
            continue
        if len(pterm[net]) != 1 or len(nterm.get(net, [])) != 1:
            continue
        pd, ppin = pterm[net][0]
        nd, npin = nterm[net][0]
        if pcol[pd["name"]] != ncol[nd["name"]]:
            continue
        if (ppin == "G") != (npin == "G"):
            continue
        direct[net] = dict(pd=pd, ppin=ppin, nd=nd, npin=npin,
                           col=pcol[pd["name"]])
    routed = {net for net, ts in total.items()
              if net not in M.POWER and len(ts) >= 2 and net not in direct}
    A_nets = [n for n in pterm if n in routed]
    B_nets = [n for n in nterm if n in routed]
    cross = [n for n in A_nets if n in nterm]

    ncols = max(len(pdev), len(ndev), 1)
    x0 = snap(ox + 0.9)
    if pdev and ndev:
        yP = snap(oy)
        yA0 = snap(yP - 1.0)
        yN = snap(yA0 - len(A_nets) * TRACK_PITCH - 1.25)
        yB0 = snap(yN - 1.0)
        top = snap(yP + 0.625)
    elif ndev:
        yP = yN = snap(oy)
        yA0 = snap(yN - 1.0)
        yB0 = snap(yN - 1.0)
        top = snap(yN + 0.625)
    elif pdev:
        yP = snap(oy)
        yA0 = snap(yP - 1.0)
        yN = None
        yB0 = snap(yA0 - len(A_nets) * TRACK_PITCH - 0.3125)
        top = snap(yP + 0.625)
    else:
        return 0.0, 0.0
    content_right = snap(x0 + (ncols - 1) * LEAF_PITCH + FAN_S + 0.6875)
    side_count = {}
    for net in sorted(direct, key=lambda z: (
            0 if direct[z]["ppin"] == "G" else 1, direct[z]["col"], z)):
        dd = direct[net]
        side = "left" if dd["ppin"] == "G" else "right"
        k = side_count.get((side, dd["col"]), 0)
        side_count[(side, dd["col"])] = k + 1
        xcol = snap(x0 + dd["col"] * LEAF_PITCH)
        dd["xcol"] = xcol
        dd["lane"] = snap(xcol + (FAN_G - 0.3125 - k * 0.3125
                                  if side == "left" else 1.0 + k * 0.3125))
    if direct:
        content_right = snap(max([content_right] + [
            dd["lane"] + 0.3125 for dd in direct.values()
            if dd["lane"] > x0]))

    pos = {}
    for i, d in enumerate(pdev):
        pos[d["name"]] = (snap(x0 + i * LEAF_PITCH), yP)
    for i, d in enumerate(ndev):
        pos[d["name"]] = (snap(x0 + i * LEAF_PITCH), yN)

    def pin_info(d, pin):
        dx, dy = pos[d["name"]]
        if pin == "G":
            return dx, dy, dx + FAN_G, "lowerRight"
        if pin == "D":
            py = dy - 0.1875 if is_p(d) else dy + 0.1875
            return dx + 0.25, py, dx + FAN_D, "lowerLeft"
        if pin == "B":
            return dx + 0.25, dy, dx + FAN_B, "lowerLeft"
        py = dy + 0.1875 if is_p(d) else dy - 0.1875
        return dx + 0.25, py, dx + FAN_S, "lowerLeft"

    pdrop, ndrop = {}, {}
    for d in pdev + ndev:
        dx, dy = pos[d["name"]]
        plan["mos"].append(dict(name=d["name"], master=d["master"],
                                w=numstr(d["w"]), l=numstr(d["l"]),
                                m=str(d["m"]), x=dx, y=dy))
        dropmap = pdrop if is_p(d) else ndrop
        for pin, net in (("G", d["g"]), ("D", d["d"]),
                         ("B", d["b"]), ("S", d["s"])):
            px, py, fan, just = pin_info(d, pin)
            if net in direct:
                lane = direct[net]["lane"]
                plan["wires"].append([snap(px), snap(py), lane, snap(py)])
                direct[net].setdefault("pys", {})[d["name"]] = snap(py)
            else:
                plan["wires"].append([snap(px), snap(py), snap(fan), snap(py)])
                if net not in routed:
                    plan["labels"].append(dict(text=net, x=snap(fan),
                                               y=snap(py), just=just,
                                               h=NET_H))
                else:
                    dropmap.setdefault(net, {})[snap(fan)] = snap(py)

    for net, dd in direct.items():
        ys = sorted(dd.get("pys", {}).values())
        if len(ys) != 2:
            continue
        lane = dd["lane"]
        plan["wires"].append([lane, ys[0], lane, ys[1]])
        plan["labels"].append(dict(
            text=net, x=lane, y=snap((ys[0] + ys[1]) / 2),
            just=("lowerRight" if dd["ppin"] == "G" else "lowerLeft"),
            h=NET_H))

    def min_x(dm, net):
        return min(dm[net]) if net in dm and dm[net] else 1e9
    lane = {}
    for k, net in enumerate(sorted(cross, key=lambda z: (
            min_x(pdrop, z), min_x(ndrop, z)))):
        lane[net] = snap(content_right + 0.5 + k * 0.3125)

    lane_y_pre = {}
    for ti, net in enumerate(sorted(B_nets, key=lambda z: min(ndrop[z]))):
        lane_y_pre[net] = snap(yB0 - ti * TRACK_PITCH)

    def emit_row(dropmap, nets, y0, is_a):
        for ti, net in enumerate(sorted(nets, key=lambda z: min(dropmap[z]))):
            ty = snap(y0 - ti * TRACK_PITCH)
            xs = sorted(dropmap[net])
            xend = lane[net] if net in lane else xs[-1]
            plan["wires"].append([xs[0], ty, xend, ty])
            for j, x in enumerate(xs):
                py = dropmap[net][x]
                plan["wires"].append([x, py, x, ty])
                if j > 0 and (j < len(xs) - 1 or net in lane):
                    plan["dots"].append([x, ty])
            if is_a or net not in lane:
                plan["labels"].append(dict(text=net, x=xs[0], y=ty,
                                           just="lowerLeft", h=NET_H))
            if is_a and net in lane:
                plan["wires"].append([xend, ty, xend, lane_y_pre[net]])

    emit_row(pdrop, A_nets, yA0, True)
    emit_row(ndrop, B_nets, yB0, False)

    left = snap(min([x0 + FAN_G - 0.6875] + [
        dd["lane"] - 0.3125 for dd in direct.values() if dd["lane"] < x0]))
    right = snap(max([content_right +
                      (len(cross) * 0.3125 if cross else 0) + 0.375] + [
        dd["lane"] + 0.3125 for dd in direct.values() if dd["lane"] > x0]))
    bottom = snap(yB0 - (len(B_nets) * TRACK_PITCH if ndev else 0) - 0.3125)
    plan["rects"].append([left, bottom, right, top])
    plan["texts"].append(dict(text=title, x=left, y=snap(top + 0.5),
                              just="lowerLeft", h=0.22))
    plan["texts"].append(dict(text=desc, x=left, y=snap(top + 0.25),
                              just="lowerLeft", h=0.12))
    return (right - left), (top - bottom) + 1.0


# ------------------------------------------------------------ label mode
def _pin_xy(d, pin):
    x, y = d["_x"], d["_y"]
    if pin == "G":
        return x, y
    if pin == "D":
        return x + 0.25, (y - 0.1875 if is_p(d) else y + 0.1875)
    if pin == "B":
        return x + 0.25, y
    return x + 0.25, (y + 0.1875 if is_p(d) else y - 0.1875)


def _route_pair(plan, net, p1, p2, kind):
    (x1, y1), (x2, y2) = p1, p2
    if kind == "right_tie":
        lane = snap(max(x1, x2) + 0.75)
        plan["wires"] += [[x1, y1, lane, y1], [lane, y1, lane, y2],
                          [lane, y2, x2, y2]]
        plan["labels"].append(dict(text=net, x=lane,
                                   y=snap((y1 + y2) / 2), just="lowerLeft",
                                   h=NET_H))
    elif kind == "left_tie":
        lane = snap(min(x1, x2) - 0.75)
        plan["wires"] += [[x1, y1, lane, y1], [lane, y1, lane, y2],
                          [lane, y2, x2, y2]]
        plan["labels"].append(dict(text=net, x=lane,
                                   y=snap((y1 + y2) / 2), just="lowerRight",
                                   h=NET_H))
    elif kind == "horizontal":
        plan["wires"].append([x1, y1, x2, y2])
        plan["labels"].append(dict(text=net, x=snap((x1 + x2) / 2), y=y1,
                                   just="lowerLeft", h=NET_H))
    elif kind == "left_bottom":
        lane = snap(min(x1, x2) - 0.75)
        ch = snap(min(y1, y2) - 0.75)
        plan["wires"] += [[x1, y1, lane, y1], [lane, y1, lane, ch],
                          [lane, ch, x2, ch], [x2, ch, x2, y2]]
        plan["labels"].append(dict(text=net, x=lane,
                                   y=snap((y1 + ch) / 2), just="lowerRight",
                                   h=NET_H))
    else:  # right_bottom
        lane = snap(max(x1, x2) + 0.75)
        ch = snap(min(y1, y2) - 0.75)
        plan["wires"] += [[x1, y1, lane, y1], [lane, y1, lane, ch],
                          [lane, ch, x2, ch], [x2, ch, x2, y2]]
        plan["labels"].append(dict(text=net, x=lane,
                                   y=snap((y1 + ch) / 2), just="lowerLeft",
                                   h=NET_H))


def add_module_labels(plan, names, ox, oy, title, desc):
    """Label mode (> N source MOS): wire only nets with exactly 2 MOS."""
    spec = M.LABEL_SPEC.get(title, {})
    pdev = [BYNAME[n] for n in spec.get("p_order")
            or [n for n in names if is_p(BYNAME[n])]]
    ndev = [BYNAME[n] for n in spec.get("n_order")
            or [n for n in names if is_n(BYNAME[n])]]
    for lst in (pdev, ndev):
        for i, d in enumerate(lst):
            if d["name"] in spec.get("swaps", {}):
                dd = dict(d)
                dd["d"], dd["s"] = spec["swaps"][d["name"]]
                lst[i] = dd
    x0 = snap(ox + 0.9)
    yP = snap(oy)
    yN = snap(oy - 3.0)
    p_cols = spec.get("p_cols") or {d["name"]: i for i, d in enumerate(pdev)}
    n_cols = spec.get("n_cols") or {d["name"]: i for i, d in enumerate(ndev)}
    ncols = max([len(pdev), len(ndev), 1] +
                [c + 1 for c in p_cols.values()] +
                [c + 1 for c in n_cols.values()])
    for d in pdev:
        c = p_cols.get(d["name"], 0)
        d["_x"], d["_y"] = snap(x0 + c * LEAF_PITCH), yP
    for d in ndev:
        c = n_cols.get(d["name"], 0)
        d["_x"], d["_y"] = snap(x0 + c * LEAF_PITCH), yN
    terms = {}
    for d in pdev + ndev:
        for pin, net in (("G", d["g"]), ("D", d["d"]),
                         ("B", d["b"]), ("S", d["s"])):
            terms.setdefault(net, []).append((d, pin))
    pairs = {}
    for net, ts in terms.items():
        if net in M.POWER or len(ts) != 2:
            continue
        if ts[0][0]["name"] == ts[1][0]["name"]:
            continue
        pairs[net] = ts
    for d in pdev + ndev:
        plan["mos"].append(dict(name=d["name"], master=d["master"],
                                w=numstr(d["w"]), l=numstr(d["l"]),
                                m=str(d["m"]), x=d["_x"], y=d["_y"]))
        for pin, net in (("G", d["g"]), ("D", d["d"]),
                         ("B", d["b"]), ("S", d["s"])):
            if net in pairs:
                continue
            px, py = _pin_xy(d, pin)
            if pin == "G":
                wire_end, just = snap(px - 0.75), "lowerRight"
            else:
                wire_end, just = snap(px + 0.6875), "lowerLeft"
            plan["wires"].append([px, py, wire_end, py])
            plan["labels"].append(dict(text=net, x=wire_end, y=py,
                                       just=just, h=NET_H))
    for net, ts in pairs.items():
        (d1, p1), (d2, p2) = ts
        q1, q2 = _pin_xy(d1, p1), _pin_xy(d2, p2)
        kind = spec.get("routes", {}).get(net)
        if kind is None:
            if p1 == "G" and p2 == "G":
                kind = "left_tie"
            elif abs(q1[1] - q2[1]) < 1e-6:
                kind = "horizontal"
            elif abs(q1[0] - q2[0]) < 1e-6:
                kind = "right_tie"
            elif p1 == "G" or p2 == "G":
                kind = "left_bottom"
            else:
                kind = "right_bottom"
        _route_pair(plan, net, q1, q2, kind)
    left = snap(x0 - 1.25)
    right = snap(x0 + (ncols - 1) * LEAF_PITCH + 2.25)
    top = snap(yP + 0.625)
    bottom = snap(yN - 1.25)
    plan["rects"].append([left, bottom, right, top])
    plan["texts"].append(dict(text=title, x=left, y=snap(top + 0.5),
                              just="lowerLeft", h=0.22))
    plan["texts"].append(dict(text=desc, x=left, y=snap(top + 0.25),
                              just="lowerLeft", h=0.12))
    return (right - left), (top - bottom) + 1.0


def add_module(plan, names, ox, oy, title, desc):
    if M.source_mos(names) > M.THRESHOLD_N:
        return add_module_labels(plan, names, ox, oy, title, desc)
    return add_module_bus(plan, names, ox, oy, title, desc)


# ------------------------------------------------------------ plan
def plan_grid_errors(plan):
    bad = []

    def chk(tag, x, y):
        for v in (x, y):
            if abs(float(v) / GRID - round(float(v) / GRID)) > 1e-6:
                bad.append((tag, x, y))
                return

    for m in plan["mos"]:
        chk("mos:" + m["name"], m["x"], m["y"])
    for w in plan["wires"]:
        chk("wire", w[0], w[1])
        chk("wire", w[2], w[3])
    for l in plan["labels"]:
        chk("label:" + l["text"], l["x"], l["y"])
    for d in plan["dots"]:
        chk("dot", d[0], d[1])
    for r in plan["rects"]:
        chk("rect", r[0], r[1])
        chk("rect", r[2], r[3])
    for t in plan["texts"]:
        chk("text:" + t["text"], t["x"], t["y"])
    for p in plan.get("port_strip", []):
        chk("port:" + p["name"], p["x"], p["y"])
    return bad


def build_plan():
    mod = {t: (names, desc) for t, names, desc in M.MODULES}
    layout = M.LAYOUT
    plan = dict(mos=[], wires=[], labels=[], dots=[], rects=[], texts=[],
                source=M.SRC, source_mos=M.SRC_MOS,
                threshold_n=M.THRESHOLD_N,
                modules=[dict(title=t, devices=n,
                              source_mos=M.source_mos(n),
                              mode=M.mode_of(n))
                         for t, n, _ in M.MODULES],
                x0=(None if M.X0 is None else
                    dict(name=M.X0["name"], master=M.X0["master"],
                         ports=[M.X0["d"], M.X0["g"], M.X0["s"]],
                         w=numstr(M.X0["w"]), l=numstr(M.X0["l"]),
                         m=str(M.X0["m"]))),
                ports=[list(p) for p in M.PORTS])

    left_x = layout.get("left_x", 10.0)
    top_y = layout.get("top_y", 16.0)
    boxes = {}
    y = top_y
    max_right = left_x
    for title in layout.get("left", []):
        names, desc = mod[title]
        w, h = add_module(plan, names, left_x, y, title, desc)
        boxes[title] = dict(x=left_x, bottom=snap(y - h), w=w, h=h)
        max_right = max(max_right, left_x + w)
        y = snap(y - h - 2.0)

    right_x = snap(max_right + layout.get("right_gap", 6.0))
    y = top_y
    for title in layout.get("right", []):
        names, desc = mod[title]
        w, h = add_module(plan, names, right_x, y, title, desc)
        boxes[title] = dict(x=right_x, bottom=snap(y - h), w=w, h=h)
        y = snap(y - h - 2.0)

    rc = layout.get("resistor")
    if rc and M.X0 is not None:
        after = rc.get("after")
        base = boxes[after]["bottom"] if after in boxes else snap(top_y - 6.0)
        rx = snap(right_x + rc.get("dx", 2.0))
        ry = snap(base - rc.get("dy", 3.0))
        wl, wr = rc.get("w_left", 1.5), rc.get("w_right", 4.0)
        ht, hb = rc.get("h_top", 1.5), rc.get("h_bottom", 2.0)
        plan["rects"].append([snap(rx - wl), snap(ry - hb),
                              snap(rx + wr), snap(ry + ht)])
        plan["texts"].append(dict(text=rc.get("title", "Series Resistor"),
                                  x=snap(rx - wl), y=snap(ry + ht + 0.5),
                                  just="lowerLeft", h=0.22))
        plan["texts"].append(dict(text=rc.get("desc", ""),
                                  x=snap(rx - wl), y=snap(ry + ht + 0.25),
                                  just="lowerLeft", h=0.12))
        plan["resistor"] = dict(x=rx, y=ry)

    for n in getattr(M, "NOTES", []):
        plan["texts"].append(dict(text=n["text"], x=snap(n["x"]),
                                  y=snap(n["y"]),
                                  just=n.get("just", "lowerLeft"),
                                  h=n.get("h", 0.12)))

    plan["texts"].append(dict(text=M.TITLE, x=snap(M.TITLE_POS[0]),
                              y=snap(M.TITLE_POS[1]),
                              just="lowerLeft", h=0.3))
    plan["texts"].append(dict(text=M.SUBTITLE, x=snap(M.SUBTITLE_POS[0]),
                              y=snap(M.SUBTITLE_POS[1]),
                              just="lowerLeft", h=0.15))

    plan["port_strip"] = [
        dict(name=name, direction=direction, x=0.0,
             y=snap(-k * 0.5625))
        for k, (name, direction) in enumerate(M.PORTS)]
    return plan


# ------------------------------------------------------------ apply
def _marker_centers(markers):
    pts = []
    for m in (markers or []):
        bb = m.b_box
        pts.append(((float(bb[0][0]) + float(bb[1][0])) / 2,
                    (float(bb[0][1]) + float(bb[1][1])) / 2))
    return pts


def inherent_warnings_ok(markers):
    left = list(getattr(M, "INHERENT_WARN", []))
    pts = _marker_centers(markers)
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


def create_symbol(ws):
    sym = ws.db.open_cell_view_by_type(M.LIB, M.CELL, "symbol",
                                       "schematicSymbol", "a")
    x1, y1, x2, y2 = M.SYM_BODY
    ws["schCreateSymbolShape"](sym, "rectangle", "outline",
                               [[x1, y1], [x2, y2]])
    H = 0.03125

    def square(x, y):
        return [[x - H, y - H], [x + H, y - H],
                [x + H, y + H], [x - H, y + H]]

    dirs = dict(M.PORTS)
    for name, side, (x, y) in M.SYM_PINS:
        ws["schDrawSymbolPin"](sym, name, dirs[name], square(x, y))
        if side == "left":
            pos, just = (x - 0.0625, y - 0.03125), "lowerRight"
        elif side == "right":
            pos, just = (x + 0.0625, y - 0.03125), "lowerLeft"
        elif side == "top":
            pos, just = (x, y + 0.0625), "lowerCenter"
        else:
            pos, just = (x, y - 0.0625), "upperCenter"
        ws["schCreateSymbolLabel"](sym, pos, "pin name", name, just, "R0",
                                   "stick", 0.0625, "normalLabel")
    ws["schCreateSymbolLabel"](sym, [x1, snap(y2 + 0.25)], "instance label",
                               "[@instanceName]", "lowerLeft", "R0", "stick",
                               0.15, "normalLabel")
    ws.db.create_label(sym, "annotate", list(M.SYM_TITLE_POS),
                       getattr(M, "SYM_TEXT", M.CELL.upper()),
                       "centerCenter", "R0", "stick", 0.25)
    ws.db.save(sym)
    ws.db.close(sym)


def apply_plan(ws, plan):
    masters = {}
    for name in sorted({d["master"] for d in M.DEV}):
        masters[name] = ws.db.open_cell_view_by_type(
            M.PDK_LIB, name, "symbol", "schematicSymbol", "r")
    res = None
    if M.X0 is not None:
        res = ws.db.open_cell_view_by_type(
            M.PDK_LIB, M.X0["master"], "symbol", "schematicSymbol", "r")
    iopin = ws.db.open_cell_view_by_type(
        "basic", "iopin", "symbol", "schematicSymbol", "r")

    create_symbol(ws)

    cv = ws.db.open_cell_view_by_type(M.LIB, M.CELL, "schematic",
                                      "schematic", "a")
    for p in plan["port_strip"]:
        ws.sch.create_pin(cv, iopin, p["name"], p["direction"], None,
                          [p["x"], p["y"]], "R0")
        ws.db.create_line(cv, "wire", [[p["x"], p["y"]],
                                       [snap(p["x"] + 1.25), p["y"]]])
        ws.sch.create_wire_label(cv, None, [snap(p["x"] + 1.25), p["y"]],
                                 p["name"], "lowerLeft", "R0", "stick",
                                 NET_H, None)

    for m in plan["mos"]:
        i = ws.sch.create_inst(cv, masters[m["master"]], m["name"],
                               [m["x"], m["y"]], "R0")
        i.w = m["w"]
        i.l = m["l"]
        i.m = m["m"]
        i.model = m["master"]
    for w in plan["wires"]:
        ws.db.create_line(cv, "wire", [[w[0], w[1]], [w[2], w[3]]])
    for l in plan["labels"]:
        ws.sch.create_wire_label(cv, None, [l["x"], l["y"]], l["text"],
                                 l["just"], "R0", "stick", l["h"], None)
    for d in plan["dots"]:
        ws.db.create_ellipse(cv, "wire",
                             [[d[0] - 0.03125, d[1] - 0.03125],
                              [d[0] + 0.03125, d[1] + 0.03125]])
    for r in plan["rects"]:
        ws.db.create_rect(cv, "annotate", [[r[0], r[1]], [r[2], r[3]]])
    for t in plan["texts"]:
        if not t["text"]:
            continue
        ws.db.create_label(cv, "annotate", [t["x"], t["y"]], t["text"],
                           t["just"], "R0", "stick", t["h"])

    if M.X0 is not None and "resistor" in plan:
        rx, ry = plan["resistor"]["x"], plan["resistor"]["y"]
        ri = ws.sch.create_inst(cv, res, M.X0["name"], [rx, ry], "R0")
        ri.w = numstr(M.X0["w"])
        ri.l = numstr(M.X0["l"])
        ri.m = str(M.X0["m"])
        try:
            ri.mismod_res = M.X0["mismod_res"]
        except Exception:
            pass
        # PLUS=(0,0), MINUS=(0,-0.375), B=(0.125,-0.1875)
        ws.db.create_line(cv, "wire",
                          [[rx, ry], [snap(rx - 0.75), ry]])
        ws.sch.create_wire_label(cv, None, [snap(rx - 0.75), ry],
                                 M.X0["d"], "lowerRight", "R0", "stick",
                                 NET_H, None)
        ws.db.create_line(cv, "wire", [[rx, snap(ry - 0.375)],
                                       [rx, snap(ry - 0.75)]])
        ws.db.create_line(cv, "wire", [[rx, snap(ry - 0.75)],
                                       [snap(rx + 1.0), snap(ry - 0.75)]])
        ws.sch.create_wire_label(cv, None,
                                 [snap(rx + 1.0), snap(ry - 0.75)],
                                 M.X0["g"], "lowerLeft", "R0", "stick",
                                 NET_H, None)
        ws.db.create_line(cv, "wire",
                          [[snap(rx + 0.125), snap(ry - 0.1875)],
                           [snap(rx + 0.75), snap(ry - 0.1875)]])
        ws.sch.create_wire_label(cv, None,
                                 [snap(rx + 0.75), snap(ry - 0.1875)],
                                 M.X0["s"], "lowerLeft", "R0", "stick",
                                 NET_H, None)
    return cv, masters, res, iopin


# ------------------------------------------------------------ verify
def verify(cv, plan):
    fails = 0
    check = None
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
    for net in sorted(set(EXPECT) | set(actual)):
        if EXPECT.get(net, set()) != actual.get(net, set()):
            fails += 1
            print("FAIL net", net, "missing",
                  sorted(EXPECT.get(net, set()) - actual.get(net, set())),
                  "extra",
                  sorted(actual.get(net, set()) - EXPECT.get(net, set())),
                  flush=True)
    print("NET CHECK:", "PASS" if fails == 0 else "FAIL", flush=True)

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
        got = (str(i.cell_name), float(i.w), float(i.l), str(i.m)) if i else None
        want = (d["master"], d["w"], d["l"], str(d["m"]))
        if got != want:
            fails += 1
            print("FAIL inst", d["name"], got, want, flush=True)
    if M.X0 is not None:
        i = insts.get(M.X0["name"])
        got = (str(i.cell_name), float(i.w), float(i.l), str(i.m)) if i else None
        want = (M.X0["master"], M.X0["w"], M.X0["l"], str(M.X0["m"]))
        if got != want:
            fails += 1
            print("FAIL inst", M.X0["name"], got, want, flush=True)

    def gok(v):
        return abs(float(v) / GRID - round(float(v) / GRID)) <= 1e-6

    bad = []
    for i in cv.instances:
        if not gok(i.xy[0]) or not gok(i.xy[1]):
            bad.append(("inst", str(i.name), list(i.xy)))
    for s in cv.shapes:
        try:
            if str(s.obj_type) in ("line", "path"):
                for p in s.points:
                    if not gok(p[0]) or not gok(p[1]):
                        bad.append(("line", list(p)))
            elif str(s.obj_type) == "label":
                if not gok(s.xy[0]) or not gok(s.xy[1]):
                    bad.append(("label", str(s.the_label), list(s.xy)))
            elif str(s.obj_type) == "ellipse":
                bb = s.b_box
                cx = (float(bb[0][0]) + float(bb[1][0])) / 2
                cy = (float(bb[0][1]) + float(bb[1][1])) / 2
                if not gok(cx) or not gok(cy):
                    bad.append(("dot", cx, cy))
        except Exception:
            pass
    print("GRID:", "OK" if not bad else "%d off-grid" % len(bad), flush=True)
    for b in bad[:10]:
        print("  ", b, flush=True)
    if bad:
        fails += 1

    return check, fails, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan-only", action="store_true",
                    help="build and check the plan; do not touch Virtuoso")
    ap.add_argument("--plan-out", default=None)
    args = ap.parse_args()

    if not getattr(M, "LIB", "") or not getattr(M, "CELL", ""):
        print("ABORT: LIB/CELL not set.  Ask the user where the schematic "
              "must be stored (server/project path + OA library + cell "
              "name) before generating.", flush=True)
        return 1

    plan = build_plan()
    bad = plan_grid_errors(plan)
    print("PLAN GRID:", "OK" if not bad else "%d off-grid" % len(bad),
          flush=True)
    for b in bad[:10]:
        print("  ", b, flush=True)
    if bad:
        print("ABORT: plan grid check failed", flush=True)
        return 1
    out = args.plan_out or (M.CELL + "_plan.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=1, ensure_ascii=False)
    print("WROTE", out, "| mos=%d wires=%d labels=%d dots=%d rects=%d texts=%d"
          % (len(plan["mos"]), len(plan["wires"]), len(plan["labels"]),
             len(plan["dots"]), len(plan["rects"]), len(plan["texts"])),
          flush=True)
    if args.plan_only:
        print("PLAN ONLY: OK", flush=True)
        return 0

    sb = os.environ.get("SKILLBRIDGE_HOME",
                        "/home/hunter/work/ncuc/skillbridge")
    sys.path.insert(0, sb)
    from skillbridge import Workspace
    ws = Workspace.open()
    if ws.dd.get_obj(M.LIB, M.CELL) is not None:
        print("ABORT: %s/%s already exists" % (M.LIB, M.CELL), flush=True)
        return 1

    cv, masters, res, iopin = apply_plan(ws, plan)
    check = ws.sch.check(cv)
    print("CHECK:", check, flush=True)
    print("markers:", [m.b_box for m in (cv.markers or [])], flush=True)
    _, fails, bad = verify(cv, plan)
    inh = inherent_warnings_ok(cv.markers)
    print("INHERENT WARNINGS:", inh, flush=True)
    warn_ok = (check[1] == 0 or (check[1] == len(getattr(M, "INHERENT_WARN", []))
                                 and inh))
    ok = (check[0] == 0 and warn_ok and fails == 0 and not bad)
    if ok:
        print("SAVE:", ws.db.save(cv), flush=True)
    else:
        print("ABORT: not saving", flush=True)
    ws.db.close(cv)
    for v in list(masters.values()) + [x for x in (res, iopin) if x is not None]:
        try:
            ws.db.close(v)
        except Exception:
            pass
    print("DONE", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
