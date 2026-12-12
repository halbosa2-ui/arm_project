"""Draws the report figures (English labels, as is common in Iraqi engineering reports)."""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = sys.argv[1] if len(sys.argv) > 1 else "figures"
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})

INK = "#1f2937"
BLUE = "#dbe7f5"; BLUE_E = "#2f5f98"
GREEN = "#dcefe0"; GREEN_E = "#2e7d4f"
AMBER = "#fbeed3"; AMBER_E = "#a86b00"
GREY = "#eceff3"; GREY_E = "#6b7280"
RED = "#f8dede"; RED_E = "#b23b3b"


def box(ax, x, y, w, h, text, fc=BLUE, ec=BLUE_E, fs=8.5, bold=False, dashed=False):
    p = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                       fc=fc, ec=ec, lw=1.2, ls="--" if dashed else "-")
    ax.add_patch(p)
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
            color=INK, fontweight="bold" if bold else "normal", linespacing=1.25)


def arrow(ax, a, b, text="", color=INK, ls="-", off=(0, 0.12), fs=7.2, rad=0.0):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=11, lw=1.1,
                                 color=color, ls=ls, connectionstyle=f"arc3,rad={rad}"))
    if text:
        ax.text((a[0] + b[0]) / 2 + off[0], (a[1] + b[1]) / 2 + off[1], text, ha="center",
                va="center", fontsize=fs, color=color,
                bbox=dict(fc="white", ec="none", pad=0.6))


def save(fig, name):
    fig.savefig(os.path.join(OUT, name), dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------- Fig 3-1: system architecture ----------
def architecture():
    fig, ax = plt.subplots(figsize=(9.2, 5.6))
    ax.set_xlim(0, 15); ax.set_ylim(0, 9.4); ax.axis("off")
    # group frames
    for (x, y, w, h, t) in [(0.2, 0.2, 4.4, 8.9, "Physical layer (conveyor cell)"),
                            (5.0, 0.2, 3.0, 8.9, "Control layer"),
                            (8.4, 0.2, 6.4, 8.9, "Decision layer (laptop, Python)")]:
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.15",
                                    fc="#fafbfc", ec="#c5cbd3", lw=1))
        ax.text(x + w / 2, y + h - 0.25, t, ha="center", va="center", fontsize=8.5,
                color=GREY_E, fontweight="bold")
    box(ax, 0.6, 7.0, 3.6, 1.2, "USB camera (1080p)\nin a light hood", GREEN, GREEN_E)
    box(ax, 0.6, 5.2, 3.6, 1.3, "Conveyor belt 90 x 20 cm\nNEMA 23 + TB6600\n24 V / 5 A supply", GREEN, GREEN_E)
    box(ax, 0.6, 3.6, 3.6, 1.1, "FC-51 IR sensor\n(object at pick point)", GREEN, GREEN_E, dashed=True)
    box(ax, 0.6, 1.9, 3.6, 1.2, "6-DOF arm ARD-025031\n6 x MG996R servos", GREEN, GREEN_E)
    box(ax, 0.6, 0.55, 3.6, 0.9, "Sorting bins A - D", GREEN, GREEN_E)
    box(ax, 5.3, 5.0, 2.4, 1.6, "Arduino Uno\nserial protocol\n115200 baud", AMBER, AMBER_E, bold=True)
    box(ax, 5.3, 2.0, 2.4, 1.6, "PCA9685\n16-ch PWM\nI2C 0x40\n5.5 V servo supply", AMBER, AMBER_E)
    box(ax, 8.8, 7.0, 2.6, 1.2, "vision.py\nMobileNetV2 (ONNX)", BLUE, BLUE_E)
    box(ax, 8.8, 4.6, 2.6, 1.6, "main.py\nprocess()\np_max >= 0.80 ?", BLUE, BLUE_E, bold=True)
    box(ax, 8.8, 1.9, 2.6, 1.3, "arm.py\npick_and_place()", BLUE, BLUE_E)
    box(ax, 11.9, 7.0, 2.3, 1.2, "agent.py\ntool-use loop", BLUE, BLUE_E)
    box(ax, 11.9, 4.6, 2.3, 1.6, "Second brain\nvault/\n(Obsidian notes)", "#ece4f6", "#6a4c93")
    box(ax, 11.9, 2.5, 2.3, 1.1, "Operator\n(ask_human)", GREY, GREY_E)
    box(ax, 11.9, 0.55, 2.3, 1.2, "Claude API\n(HTTPS)", GREY, GREY_E, dashed=True)

    arrow(ax, (4.2, 7.6), (8.8, 7.6), "USB video frames", off=(0, 0.18))
    arrow(ax, (10.1, 7.0), (10.1, 6.2), "top-3", off=(-0.45, 0))
    arrow(ax, (11.4, 5.9), (11.9, 7.2), "< 0.80", off=(-0.35, 0.05), color=AMBER_E)
    arrow(ax, (13.05, 7.0), (13.05, 6.2), "read", off=(0.45, 0), color="#6a4c93")
    ax.add_patch(FancyArrowPatch((14.2, 7.4), (14.2, 1.3), arrowstyle="<|-|>", mutation_scale=10,
                                 lw=1.0, color=GREY_E, ls="--", connectionstyle="arc3,rad=-0.25"))
    arrow(ax, (11.4, 4.9), (11.9, 3.2), "ask", off=(-0.1, 0.1), color=GREY_E)
    arrow(ax, (11.4, 5.3), (11.9, 5.3), "", color="#6a4c93")
    arrow(ax, (10.1, 4.6), (10.1, 3.2), "bin pose", off=(0.55, 0))
    ax.add_patch(FancyArrowPatch((8.8, 2.6), (7.7, 5.4), arrowstyle="<|-|>", mutation_scale=11,
                                 lw=1.1, color=INK))
    ax.text(8.55, 4.3, "USB serial\nPOSE / MOVE\nOK / DONE", fontsize=6.8, ha="center", color=INK,
            bbox=dict(fc="white", ec="none", pad=0.6))
    arrow(ax, (6.5, 5.0), (6.5, 3.6), "I2C", off=(0.3, 0))
    arrow(ax, (5.3, 2.6), (4.2, 2.6), "PWM x 6", off=(0, 0.18))
    arrow(ax, (5.3, 5.5), (4.2, 5.7), "STEP / DIR", off=(0, 0.2))
    arrow(ax, (4.2, 4.1), (5.3, 5.1), "", ls="--")
    arrow(ax, (2.4, 1.9), (2.4, 1.45), "")
    save(fig, "fig3_1_architecture.png")


# ---------- Fig 3-2: decision flowchart ----------
def flowchart():
    fig, ax = plt.subplots(figsize=(7.6, 8.6))
    ax.set_xlim(0, 12); ax.set_ylim(0, 14); ax.axis("off")

    def diamond(cx, cy, w, h, text):
        ax.add_patch(plt.Polygon([(cx, cy + h / 2), (cx + w / 2, cy), (cx, cy - h / 2), (cx - w / 2, cy)],
                                 fc=AMBER, ec=AMBER_E, lw=1.2))
        ax.text(cx, cy, text, ha="center", va="center", fontsize=8.3, color=INK)

    box(ax, 3.5, 12.9, 5, 0.8, "Object stops at the pick point", GREY, GREY_E)
    box(ax, 3.5, 11.6, 5, 0.9, "Capture frame -> crop -> 224x224\nMobileNetV2 -> softmax -> top-3", BLUE, BLUE_E)
    diamond(6, 10.0, 4.6, 1.5, "p_max >= tau\n(tau = 0.80) ?")
    box(ax, 0.2, 8.0, 3.6, 0.9, "Fast path:\nlabel = vision top-1", GREEN, GREEN_E)
    box(ax, 4.2, 7.9, 5.6, 1.1, "Slow path: agent reads class notes\nand active rules, returns Decision", "#ece4f6", "#6a4c93")
    diamond(7.0, 6.2, 4.2, 1.4, "agent asks\nthe user ?")
    box(ax, 7.6, 4.2, 4.2, 0.95, "Operator confirms or types\nthe correct class", GREY, GREY_E)
    diamond(9.7, 2.75, 3.6, 1.2, "different from\nagent label ?")
    box(ax, 9.0, 0.3, 2.9, 1.0, "Save correction\n(update class notes)", RED, RED_E)
    box(ax, 0.6, 4.2, 5.4, 1.1, "Map label to bin\n(unknown class -> bin_D, new class note)", BLUE, BLUE_E)
    box(ax, 0.6, 2.2, 5.4, 1.1, "arm.pick_and_place(bin)\npick > grip > lift > bin > release > home", BLUE, BLUE_E)
    box(ax, 0.6, 0.3, 5.4, 1.0, "vault.log_decision()\n(jsonl + daily Markdown note)", "#ece4f6", "#6a4c93")

    arrow(ax, (6, 12.9), (6, 12.5)); arrow(ax, (6, 11.6), (6, 10.75))
    arrow(ax, (3.7, 10.0), (2.0, 8.9), "yes", off=(-0.3, 0.15), color=GREEN_E)
    arrow(ax, (7.0, 9.25), (7.0, 9.0), "", color=AMBER_E)
    ax.text(7.35, 9.25, "no", fontsize=7.5, color=AMBER_E)
    arrow(ax, (7.0, 7.9), (7.0, 6.9))
    arrow(ax, (7.0, 5.5), (8.6, 5.15), "yes", off=(0.0, 0.2))
    arrow(ax, (4.9, 6.2), (4.0, 5.3), "no", off=(-0.15, 0.2))
    arrow(ax, (2.0, 8.0), (2.4, 5.3))
    arrow(ax, (9.7, 4.2), (9.7, 3.35))
    arrow(ax, (10.3, 2.15), (10.4, 1.3), "yes", off=(0.45, 0))
    arrow(ax, (7.9, 2.75), (6.0, 4.5), "no", off=(0.1, 0.2))
    arrow(ax, (9.0, 0.8), (6.0, 4.4), "", ls="--", rad=0.25)
    arrow(ax, (3.3, 4.2), (3.3, 3.3)); arrow(ax, (3.3, 2.2), (3.3, 1.3))
    save(fig, "fig3_2_flowchart.png")


# ---------- Fig 3-3: stepper wiring ----------
def stepper_wiring():
    fig, ax = plt.subplots(figsize=(9, 4.6))
    ax.set_xlim(0, 15); ax.set_ylim(0, 7.4); ax.axis("off")
    box(ax, 0.3, 2.3, 3.0, 3.6, "Arduino Uno\n\nD3\nD4\nD5\nGND", AMBER, AMBER_E)
    box(ax, 5.3, 1.3, 3.8, 5.0, "TB6600 driver\n\nPUL+  PUL-\nDIR+  DIR-\nENA+  ENA-\n\nA+  A-  B+  B-\nVCC  GND", GREY, GREY_E)
    box(ax, 11.3, 3.5, 3.3, 2.6, "NEMA 23 stepper\n57HD6013\n1.8 deg / step", GREEN, GREEN_E)
    box(ax, 11.3, 0.4, 3.3, 2.2, "Switching supply\n24 V DC, 5 A, 120 W\n(220 V AC input)", RED, RED_E)
    for y, lab in [(5.0, "D3 -> PUL+ (step pulse)"), (4.4, "D4 -> DIR+ (direction)"),
                   (3.8, "D5 -> ENA+ (LOW = enabled)")]:
        arrow(ax, (3.3, y), (5.3, y), lab, off=(0, 0.2), fs=7)
    arrow(ax, (3.3, 2.8), (5.3, 2.8), "GND -> PUL- / DIR- / ENA-", off=(0, -0.25), fs=7)
    for y, lab, c in [(5.4, "black A+", INK), (4.9, "green A-", GREEN_E), (4.4, "red B+", RED_E),
                      (3.9, "blue B-", BLUE_E)]:
        arrow(ax, (9.1, y), (11.3, y), lab, off=(0, 0.17), fs=6.8, color=c)
    arrow(ax, (11.3, 1.9), (9.1, 1.9), "+V -> VCC", off=(0, 0.18), fs=7, color=RED_E)
    arrow(ax, (11.3, 1.2), (9.1, 1.6), "COM -> GND", off=(0, -0.25), fs=7)
    ax.text(5.6, -0.25, "Microstep S1-S3 = ON ON OFF (full step)   |   current S4-S6 = ON ON ON (0.5 A start)",
            ha="center", fontsize=7.4, color=GREY_E)
    save(fig, "fig3_3_stepper_wiring.png")


# ---------- Fig 3-4: serial sequence ----------
def sequence():
    fig, ax = plt.subplots(figsize=(8.4, 5.4))
    ax.set_xlim(0, 12); ax.set_ylim(0, 9); ax.axis("off")
    cols = [(1.5, "main.py"), (4.6, "arm.py"), (7.7, "Arduino Uno"), (10.6, "PCA9685 / servos")]
    for x, t in cols:
        box(ax, x - 1.15, 8.0, 2.3, 0.7, t, BLUE if x < 7 else AMBER, BLUE_E if x < 7 else AMBER_E, bold=True)
        ax.plot([x, x], [0.3, 8.0], color="#b8bec7", lw=1, ls="--")
    msgs = [(1.5, 4.6, 7.4, "pick_and_place('bin_B')", INK, "-"),
            (4.6, 7.7, 6.7, "POSE 90 70 100 100 90 60", INK, "-"),
            (7.7, 4.6, 6.2, "OK", AMBER_E, "--"),
            (7.7, 10.6, 5.7, "PWM ramp 1 deg / 15 ms", INK, "-"),
            (7.7, 4.6, 5.0, "DONE", AMBER_E, "--"),
            (4.6, 7.7, 4.3, "MOVE 5 100   (close gripper)", INK, "-"),
            (7.7, 4.6, 3.6, "OK ... DONE", AMBER_E, "--"),
            (4.6, 7.7, 2.9, "POSE <bin_B>  (gripper forced closed)", INK, "-"),
            (7.7, 4.6, 2.2, "OK ... DONE", AMBER_E, "--"),
            (4.6, 7.7, 1.5, "MOVE 5 60  /  POSE <home>", INK, "-"),
            (4.6, 1.5, 0.8, "return", AMBER_E, "--")]
    for x1, x2, y, t, c, ls in msgs:
        arrow(ax, (x1, y), (x2, y), t, color=c, ls=ls, off=(0, 0.2), fs=7.2)
    save(fig, "fig3_4_sequence.png")


# ---------- Fig 1-1: timeline ----------
def gantt():
    fig, ax = plt.subplots(figsize=(8.6, 3.4))
    months = ["Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar", "Apr", "May", "Jun"]
    tasks = [("Literature review & requirements", 0, 2.0, GREY_E),
             ("Software: arm, agent, vault (dry-run)", 0.6, 1.6, BLUE_E),
             ("Laptop camera vision test", 1.4, 0.8, BLUE_E),
             ("Hardware: servos, PCA9685, stepper", 1.8, 2.4, AMBER_E),
             ("Belt frame, camera hood, lighting", 3.0, 2.0, AMBER_E),
             ("Dataset + transfer learning (Colab)", 3.5, 2.5, BLUE_E),
             ("Integration & calibration", 5.0, 2.0, GREEN_E),
             ("Experiments: with / without memory", 6.5, 1.8, GREEN_E),
             ("Final report & defence", 7.8, 1.7, RED_E)]
    for i, (t, s, d, c) in enumerate(tasks):
        ax.barh(i, d, left=s, color=c, alpha=0.85, height=0.55)
    ax.set_yticks(range(len(tasks))); ax.set_yticklabels([t[0] for t in tasks], fontsize=7.8)
    ax.invert_yaxis()
    ax.set_xticks([m + 0.5 for m in range(10)]); ax.set_xticklabels(months, fontsize=8)
    ax.set_xlim(0, 10)
    ax.axvline(3.25, color=RED_E, lw=1.2, ls="--")
    ax.text(3.3, -0.75, "report date (Dec 2026)", fontsize=7, color=RED_E)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", color="#e5e7eb"); ax.set_axisbelow(True)
    ax.set_xlabel("Academic year 2026 / 2027", fontsize=8)
    save(fig, "fig1_1_timeline.png")


# ---------- Fig 3-5: vault structure ----------
def vault_tree():
    fig, ax = plt.subplots(figsize=(8.4, 3.9))
    ax.set_xlim(0, 12); ax.set_ylim(0, 6); ax.axis("off")
    box(ax, 4.8, 4.8, 2.4, 0.8, "vault/", "#ece4f6", "#6a4c93", bold=True, fs=9.5)
    items = [(0.1, "classes/", "one note per class\nfeatures, confusions\n[[links]]", "R: agent   W: code"),
             (2.5, "rules/active/", "human-approved\nrules", "R: agent   W: human"),
             (4.9, "rules/proposed/", "rules suggested\nby the agent", "W: agent only"),
             (7.3, "decisions/", "log.jsonl +\ndaily note", "W: code only"),
             (9.7, "corrections/", "operator fixes\n(predicted vs correct)", "W: code only")]
    for x, name, desc, perm in items:
        box(ax, x, 2.4, 2.2, 1.6, f"{name}\n\n{desc}", "#f5f1fa", "#6a4c93", fs=7.6)
        ax.text(x + 1.1, 1.95, perm, ha="center", fontsize=7, color=GREY_E)
        arrow(ax, (6, 4.8), (x + 1.1, 4.0), "", color="#6a4c93")
    ax.text(6, 0.9, "R = read, W = write.  Permissions are enforced in vault.py / agent.py, not only in the prompt.",
            ha="center", fontsize=7.6, color=INK)
    save(fig, "fig3_5_vault.png")


architecture(); flowchart(); stepper_wiring(); sequence(); gantt(); vault_tree()
print("figures ok")
