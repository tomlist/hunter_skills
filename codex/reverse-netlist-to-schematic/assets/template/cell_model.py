"""Cell model for netlist -> schematic.

Drawing rules live in the schematic_rules skill (sch_rules.md); rule IDs used
below (A1/A2/A3/M1/E3/...) refer to that file.

Copy the template directory to your work dir, then fill this file from the
`analyze_netlist.py` output.  Only this file should be cell-specific; the
generic scripts read it.

Every deviation from the source netlist must be justified by a rule in
schematic_rules (A1/A2 merge, A3 branch merge with mapping table, ...).
"""

# ---------------------------------------------------------------- source
SRC = "cell.sp"                 # netlist next to this file
SRC_MOS = 0                     # MOS instance count (sum of m equals it here)

# TARGET LOCATION - ASK THE USER before filling these.  It depends on the
# project: which server/project path, which OA library, which cell name.
# Do not silently default to "test".  Leave empty -> scripts abort.
LIB = ""                        # ASK USER: OA library (must be in cds.lib)
CELL = ""                       # ASK USER: cell name to create
PDK_LIB = "smic13mmrf_1233"     # library with MOS / resistor symbols

# ---------------------------------------------------------------- titles
TITLE = "CELL - one-line function"
SUBTITLE = "merged from cell.sp: N MOS -> M devices + X0"
TITLE_POS = (10.0, 19.0)        # 0.0625 grid
SUBTITLE_POS = (10.0, 18.5625)

THRESHOLD_N = 5                 # M1: source-m sum > N -> label mode

# ---------------------------------------------------------------- ports
# (name, direction), in port-strip / symbol order.
# Direction: input / output / inputOutput.
PORTS = [
    ("VDD33", "inputOutput"),
    ("VSSD", "inputOutput"),
    ("VSS", "inputOutput"),
    ("VDD", "inputOutput"),
    ("PAD", "inputOutput"),
    ("C", "output"),
    ("FP", "input"),
]

# ---------------------------------------------------------------- symbol
SYM_BODY = (-2.0, -1.5, 2.0, 1.5)   # x1, y1, x2, y2 (grid)
SYM_TEXT = "CELL"                    # body text (defaults to CELL.upper())
SYM_TITLE_POS = (0.0, 0.875)         # annotation text, must be on grid
# (name, side, (x, y)); side in left / right / top / bottom
SYM_PINS = [
    ("FP", "left", (-2.0, 0.0)),
    ("VDD33", "top", (-0.75, 1.5)),
    ("VDD", "top", (0.75, 1.5)),
    ("VSSD", "bottom", (-0.75, -1.5)),
    ("VSS", "bottom", (0.75, -1.5)),
    ("PAD", "right", (2.0, 0.75)),
    ("C", "right", (2.0, -0.75)),
]

# ---------------------------------------------------------------- devices
# Merged devices: identical model/W/L/G/B with the same unordered D/S set
# are merged by summing m (A1/A2, see schematic_rules).  D/S orientation is chosen explicitly
# and must match LABEL_SPEC["swaps"] below.
DEV = [
    # dict(name="M1_4", master="n33", w=4e-06, l=3.5e-07, m=4,
    #      d="11", g="10", s="VSS", b="VSS"),
]
BYNAME = {d["name"]: d for d in DEV}

# Optional 3-terminal series resistor (rndifsab_ckt).
# Set None if the cell has none.
X0 = None
# X0 = dict(name="X0", master="rndifsab_ckt",
#           d="PAD", g="10", s="VSSD", b="VSSD",
#           w=2e-06, l=8.565e-06, m=1, mismod_res="1")

# ---------------------------------------------------------------- modules
# (title, [device names], one-line description)
MODULES = [
    # ("Level Shifter", ["M1_4", "M2"], "10 -> 11 -> 12"),
]

# Label mode (M1, see schematic_rules) for modules whose source-m sum > THRESHOLD_N.
# Only nets with exactly 2 MOS are wired; all others use labels.
#   p_order/n_order : left-to-right device order per row (M2: inputs left)
#   p_cols/n_cols   : explicit columns (allows gaps)
#   swaps           : {device: (d_net, s_net)} must equal DEV orientation
#   routes          : {net: right_tie | left_tie | horizontal |
#                            left_bottom | right_bottom}
LABEL_SPEC = {
    # "Level Shifter": dict(
    #     p_order=["M1", "M2"], p_cols={"M1": 0, "M2": 1},
    #     n_order=["M3"], n_cols={"M3": 1},
    #     swaps={"M2": ("13", "11")},
    #     routes={"12": "right_tie", "13": "horizontal"}),
}

# ---------------------------------------------------------------- layout
LAYOUT = dict(
    left_x=10.0,
    top_y=16.0,
    right_gap=6.0,
    left=[],        # module titles stacked top -> bottom
    right=[],       # module titles stacked top -> bottom
    # resistor=None,
    # resistor=dict(after="ESD / PAD Protection", dx=2.0, dy=3.0,
    #               title="PAD Series Resistor",
    #               desc="X0 rndifsab: PAD - 10, bulk VSSD",
    #               w_left=1.5, w_right=4.0, h_top=1.5, h_bottom=2.0),
)

# Extra annotate notes (x, y must be on the 0.0625 grid).
NOTES = [
    # dict(text="FP: reserved port (no internal device)", x=0.0, y=-4.125,
    #      just="lowerLeft", h=0.12),
]

# E3 (see schematic_rules): marker coordinates of CDL-inherent schCheck warnings that are
# allowed to remain (e.g. a declared but unused port).  Empty = clean view.
INHERENT_WARN = []

# Power / ground nets: each pin gets its own stub + label, never joined.
POWER = {"VDD", "VSS", "VDD33", "VSSD", "VDDP", "VDDC"}


# ---------------------------------------------------------------- helpers
def is_p(d):
    return d["master"].lower().startswith("p")


def is_n(d):
    return d["master"].lower().startswith("n")


def source_mos(names):
    return sum(BYNAME[n]["m"] for n in names)


def mode_of(names):
    return "label" if source_mos(names) > THRESHOLD_N else "bus"
