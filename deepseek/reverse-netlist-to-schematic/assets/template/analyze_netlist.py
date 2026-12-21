#!/usr/bin/env python3
"""Parse the source netlist, merge MOS (A1/A2, see schematic-rules), verify cell_model.py.

Writes <CELL>_model.json.  Run locally; does not touch Virtuoso.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cell_model as M


def parse(path):
    lines = [l.strip() for l in open(path, encoding="utf-8")
             if l.strip() and not l.lstrip().startswith("*")]
    sub = lines[0].split()
    if sub[0].upper() != ".SUBCKT":
        raise SystemExit("not a .SUBCKT netlist: %s" % lines[0])
    ports = sub[2:]
    mos, xs = [], []
    for line in lines[1:]:
        t = line.split()
        if not t or t[0].upper().startswith(".ENDS"):
            continue
        if t[0].upper().startswith("M"):
            kv = {a.split("=")[0].lower(): a.split("=")[1]
                  for a in t[6:] if "=" in a}
            for k in ("w", "l"):
                if k not in kv:
                    raise SystemExit("MOS %s missing %s" % (t[0], k))
            mos.append(dict(name=t[0], d=t[1], g=t[2], s=t[3], b=t[4],
                            model=t[5], w=float(kv["w"]), l=float(kv["l"]),
                            m=int(kv.get("m", 1))))
        elif t[0].upper().startswith("X"):
            # Xname n1 n2 ... subckt [k=v ...]
            plain = [a for a in t[1:] if "=" not in a]
            kv = {a.split("=")[0].lower(): a.split("=")[1]
                  for a in t[1:] if "=" in a}
            xs.append(dict(name=t[0], nodes=plain[:-1], master=plain[-1],
                           params=kv))
    return ports, mos, xs


def key(d):
    return (d["model"], round(d["w"], 15), round(d["l"], 15),
            d["g"], d["b"], tuple(sorted((d["d"], d["s"]))))


def main():
    if not getattr(M, "LIB", "") or not getattr(M, "CELL", ""):
        raise SystemExit(
            "ABORT: LIB/CELL not set.  Ask the user where the schematic must "
            "be stored (server/project path + OA library + cell name) before "
            "running.  Do not default to an existing library.")
    src = os.path.join(HERE, M.SRC)
    if not os.path.exists(src):
        raise SystemExit("source netlist not found: %s" % src)
    ports, mos, xs = parse(src)
    fails = []

    want_ports = [p for p, _ in M.PORTS]
    if ports != want_ports:
        fails.append("ports differ: netlist=%s model=%s" % (ports, want_ports))
    sym_names = [p[0] for p in getattr(M, "SYM_PINS", [])]
    if sorted(sym_names) != sorted(want_ports):
        fails.append("SYM_PINS differ from PORTS: %s vs %s"
                     % (sym_names, want_ports))
    msum = sum(d["m"] for d in mos)
    if len(mos) != M.SRC_MOS or msum != M.SRC_MOS:
        fails.append("MOS count/m sum: %d/%d, model expects %d"
                     % (len(mos), msum, M.SRC_MOS))

    if M.X0 is None:
        if xs:
            fails.append("X instances present but X0 is None: %s"
                         % [(x["name"], x["master"]) for x in xs])
    else:
        hit = [x for x in xs if x["name"] == M.X0["name"]]
        if len(hit) != 1:
            fails.append("X0 instance not found exactly once")
        else:
            x = hit[0]
            if x["master"] != M.X0["master"]:
                fails.append("X0 master %s != %s"
                             % (x["master"], M.X0["master"]))
            if x["nodes"] != [M.X0["d"], M.X0["g"], M.X0["s"]]:
                fails.append("X0 nodes %s != %s"
                             % (x["nodes"], [M.X0["d"], M.X0["g"], M.X0["s"]]))

    groups = {}
    for d in mos:
        groups.setdefault(key(d), []).append(d)

    merged, used = [], set()
    for d in M.DEV:
        k = key(dict(model=d["master"], w=d["w"], l=d["l"],
                     d=d["d"], s=d["s"], g=d["g"], b=d["b"]))
        if k not in groups:
            fails.append("no source group for %s" % d["name"])
            continue
        if k in used:
            fails.append("source group used twice: %s" % d["name"])
        used.add(k)
        g = groups[k]
        gm = sum(x["m"] for x in g)
        if gm != d["m"]:
            fails.append("%s m=%d but source m=%d (%s)"
                         % (d["name"], d["m"], gm,
                            ",".join(x["name"] for x in g)))
        merged.append(dict(name=d["name"], master=d["master"], w=d["w"],
                           l=d["l"], m=d["m"], d=d["d"], g=d["g"],
                           s=d["s"], b=d["b"],
                           sources=[x["name"] for x in g], source_m=gm))
    for k, g in groups.items():
        if k not in used:
            fails.append("unused source group: %s"
                         % ",".join(x["name"] for x in g))

    total = sum(d["m"] for d in M.DEV)
    if total != M.SRC_MOS:
        fails.append("merged m sum %d != SRC_MOS %d" % (total, M.SRC_MOS))

    # module coverage
    seen = {}
    for title, names, _ in M.MODULES:
        for n in names:
            if n not in M.BYNAME:
                fails.append("module %s references unknown device %s"
                             % (title, n))
            elif n in seen:
                fails.append("device %s in modules %s and %s"
                             % (n, seen[n], title))
            seen[n] = title
    for d in M.DEV:
        if d["name"] not in seen:
            fails.append("device %s not assigned to a module" % d["name"])
    left_right = list(M.LAYOUT.get("left", [])) + \
        list(M.LAYOUT.get("right", []))
    mod_titles = {t for t, _, _ in M.MODULES}
    for t in left_right:
        if t not in mod_titles:
            fails.append("LAYOUT references unknown module %s" % t)
    for t in mod_titles:
        if t not in left_right:
            fails.append("module %s is not placed in LAYOUT.left/right" % t)
    for t in LABEL_SPEC_TITLES():
        if t not in mod_titles:
            fails.append("LABEL_SPEC references unknown module %s" % t)

    print("PORTS:", ports)
    print("MOS:", len(mos), "m sum:", msum,
          "X:", [(x["name"], x["nodes"], x["master"]) for x in xs])
    print("MERGED: %d devices, m sum %d" % (len(M.DEV), total))
    for d in merged:
        print("  %-8s %-4s w=%-9.3g l=%-9.3g m=%-2d D=%-5s G=%-5s S=%-5s "
              "B=%-5s  <- %s"
              % (d["name"], d["master"], d["w"], d["l"], d["m"],
                 d["d"], d["g"], d["s"], d["b"], ",".join(d["sources"])))
    for title, names, _ in M.MODULES:
        print("MODULE %-30s source_m=%-3d mode=%s"
              % (title, M.source_mos(names), M.mode_of(names)))

    out = dict(source=M.SRC, mos_count=len(mos), mos_m_sum=msum,
               ports=ports,
               x0=(None if M.X0 is None else
                   dict(name=M.X0["name"], master=M.X0["master"],
                        nodes=[M.X0["d"], M.X0["g"], M.X0["s"]])),
               merged=merged, threshold_n=M.THRESHOLD_N,
               modules=[dict(title=t, devices=n,
                             source_mos=M.source_mos(n), mode=M.mode_of(n))
                        for t, n, _ in M.MODULES])
    path = os.path.join(HERE, M.CELL + "_model.json")
    json.dump(out, open(path, "w", encoding="utf-8"), indent=1,
              ensure_ascii=False)
    print("WROTE", path)

    if fails:
        print("STRUCT/MERGE CHECK: FAIL")
        for f in fails:
            print("  -", f)
        return 1
    print("STRUCT/MERGE CHECK: PASS")
    return 0


def LABEL_SPEC_TITLES():
    return list(getattr(M, "LABEL_SPEC", {}).keys())


if __name__ == "__main__":
    sys.exit(main())
