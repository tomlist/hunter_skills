"""PIDR example: 91 MOS -> 13 devices + X0 (generated 2026-11-19).

Copy this file to a work dir as `cell_model.py` together with the template
scripts to reproduce test/pidr.  FP is a reserved port: pidr.sp declares it
but no internal device uses it, hence the two INHERENT_WARN markers.
"""

SRC = "pidr.sp"
SRC_MOS = 91
LIB = "test"
CELL = "pidr"
PDK_LIB = "smic13mmrf_1233"

TITLE = "PIDR - PAD input / level shifter / output buffer"
SUBTITLE = "merged from pidr.sp: 91 MOS -> 13 devices + X0"
TITLE_POS = (10.0, 19.0)
SUBTITLE_POS = (10.0, 18.5625)
THRESHOLD_N = 5

PORTS = [
    ("VDD33", "inputOutput"),
    ("VSSD", "inputOutput"),
    ("VSS", "inputOutput"),
    ("VDD", "inputOutput"),
    ("PAD", "inputOutput"),
    ("C", "output"),
    ("FP", "input"),
]

SYM_BODY = (-2.0, -1.5, 2.0, 1.5)
SYM_TEXT = "PIDR"
SYM_TITLE_POS = (0.0, 0.875)
SYM_PINS = [
    ("FP", "left", (-2.0, 0.0)),
    ("VDD33", "top", (-0.75, 1.5)),
    ("VDD", "top", (0.75, 1.5)),
    ("VSSD", "bottom", (-0.75, -1.5)),
    ("VSS", "bottom", (0.75, -1.5)),
    ("PAD", "right", (2.0, 0.75)),
    ("C", "right", (2.0, -0.75)),
]

DEV = [
    dict(name="M57_80", master="p33", w=2.3e-06, l=3e-07, m=16,
         d="12", g="11", s="VDD", b="VDD"),
    dict(name="M70_84", master="p33", w=2.3e-06, l=3e-07, m=8,
         d="13", g="10", s="VDD33", b="VDD33"),
    dict(name="M85_94", master="p33", w=2.3e-06, l=3e-07, m=8,
         d="13", g="10", s="11", b="VDD33"),
    dict(name="M45_93", master="p33", w=1.85e-05, l=3e-07, m=18,
         d="PAD", g="VDD33", s="VDD33", b="VDD33"),
    dict(name="M29_32", master="p12", w=2.7e-06, l=1.3e-07, m=4,
         d="14", g="12", s="VDD", b="VDD"),
    dict(name="M33_44", master="p12", w=2.7e-06, l=1.3e-07, m=12,
         d="C", g="14", s="VDD", b="VDD"),
    dict(name="M23_24", master="n33", w=4e-06, l=3.5e-07, m=2,
         d="11", g="10", s="VSS", b="VSS"),
    dict(name="M27", master="n33", w=4e-06, l=3.5e-07, m=1,
         d="VSS", g="11", s="12", b="VSS"),
    dict(name="M8", master="n33", w=4e-06, l=3.5e-07, m=1,
         d="VSSD", g="VDD33", s="9", b="VSSD"),
    dict(name="M9_28", master="n33", w=2.8e-05, l=4e-07, m=16,
         d="PAD", g="9", s="VSSD", b="VSSD"),
    dict(name="M21", master="n33", w=1e-06, l=1e-05, m=1,
         d="10", g="VDD33", s="VSS", b="VSS"),
    dict(name="M4", master="n12", w=4.6e-06, l=1.3e-07, m=1,
         d="VSS", g="12", s="14", b="VSS"),
    dict(name="M5_7", master="n12", w=4.6e-06, l=1.3e-07, m=3,
         d="C", g="14", s="VSS", b="VSS"),
]
BYNAME = {d["name"]: d for d in DEV}

X0 = dict(name="X0", master="rndifsab_ckt",
          d="PAD", g="10", s="VSSD", b="VSSD",
          w=2e-06, l=8.565e-06, m=1, mismod_res="1")

MODULES = [
    ("Input Pulldown", ["M21"],
     "M21 n33 1u/10u: node 10 weak pull-down (G=VDD33, S/B=VSS)"),
    ("Level Shifter",
     ["M57_80", "M70_84", "M85_94", "M23_24", "M27"],
     "10 -> 11 -> 12 (13 bias): M57..M80 m=16, M70..M84 m=8, "
     "M85..M94 m=8, M23/M24 m=2, M27 m=1"),
    ("INV chain 12 -> 14 -> C", ["M29_32", "M4", "M33_44", "M5_7"],
     "cascaded inverters: M29..M32/M4 -> M33..M44/M5"),
    ("ESD / PAD Protection", ["M45_93", "M9_28", "M8"],
     "M45 m=18 PAD-VDD33; M9..M28 m=16 PAD-VSSD; M8 gate bias 9"),
]

LABEL_SPEC = {
    "Level Shifter": dict(
        p_order=["M70_84", "M85_94", "M57_80"],
        p_cols={"M70_84": 0, "M85_94": 1, "M57_80": 2},
        n_order=["M23_24", "M27"],
        n_cols={"M23_24": 0, "M27": 2},
        swaps={"M85_94": ("13", "11")},
        routes={"12": "right_tie", "13": "horizontal"}),
    "ESD / PAD Protection": dict(
        p_order=["M45_93"],
        n_order=["M9_28", "M8"],
        routes={"PAD": "right_tie", "9": "left_bottom"}),
    "INV chain 12 -> 14 -> C": dict(
        p_order=["M29_32", "M33_44"],
        p_cols={"M29_32": 0, "M33_44": 1},
        n_order=["M4", "M5_7"],
        n_cols={"M4": 0, "M5_7": 1},
        routes={"12": "left_tie", "C": "right_tie"}),
}

LAYOUT = dict(
    left_x=10.0,
    top_y=16.0,
    right_gap=6.0,
    left=["Input Pulldown", "Level Shifter", "INV chain 12 -> 14 -> C"],
    right=["ESD / PAD Protection"],
    resistor=dict(after="ESD / PAD Protection", dx=2.0, dy=3.0,
                  title="PAD Series Resistor",
                  desc="X0 rndifsab 2u/8.565u: PAD - 10, bulk VSSD",
                  w_left=1.5, w_right=4.0, h_top=1.5, h_bottom=2.0),
)

NOTES = [
    dict(text="FP: reserved port (no internal device in pidr.sp)",
         x=0.0, y=-4.125, just="lowerLeft", h=0.12),
]

INHERENT_WARN = [(0.0, -3.375), (1.25, -3.375)]

POWER = {"VDD", "VSS", "VDD33", "VSSD", "VDDP", "VDDC"}


def is_p(d):
    return d["master"].lower().startswith("p")


def is_n(d):
    return d["master"].lower().startswith("n")


def source_mos(names):
    return sum(BYNAME[n]["m"] for n in names)


def mode_of(names):
    return "label" if source_mos(names) > THRESHOLD_N else "bus"
