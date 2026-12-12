"""
kinematics.py: turns a point on the belt (x, y, z in cm) into the 6 servo angles (inverse kinematics).

Coordinates (all in cm), measured from the arm:
  origin = the point on the belt surface level directly under the base's turning axis
  x      = forward (towards the arm's front)
  y      = to the left (negative = to the right)
  z      = up from the belt surface

The arm is treated as: base turn + a 2-link arm (shoulder, elbow) + wrist pitch + wrist roll.
The gripper points straight down when it can; if the point is too far for that, the gripper is
tilted a little (up to 50 degrees from vertical).

Servo angle = center + sign * (joint angle - joint angle when the arm stands straight up)
  "center" = the servo's value when the arm stands straight up, front facing forward,
             and the jaws open/close towards the front and back.
  "sign"   = +1 or -1, the direction the servo turns (found in the calibration, see the guide).

Examples:
  python kinematics.py 18 0          # servo angles for the point x=18, y=0 at pick height
  python kinematics.py 15 5 3 30     # x, y, z and grasp angle in degrees
  python kinematics.py --map         # saves reach_map.png: where the arm can reach
"""
import argparse
import json
import math

from arm import LIMITS

JOINTS = ["base", "shoulder", "elbow", "wrist_pitch", "wrist_roll"]
# Joint angles (degrees) when the arm stands straight up
UPRIGHT = {"base": 0.0, "shoulder": 90.0, "elbow": 0.0, "wrist_pitch": 0.0, "wrist_roll": 0.0}
TILTS = range(-90, -39, 5)  # gripper angle from horizontal: -90 = straight down


class Unreachable(ValueError):
    pass


def _norm90(a):
    """Angle in (-90, 90]: the gripper is symmetric, so a grasp at a and a+180 is the same."""
    a = (a + 90.0) % 180.0 - 90.0
    return 90.0 if a == -90.0 else a


class Kinematics:
    def __init__(self, geo):
        self.h = float(geo["base_height"])
        self.a1 = float(geo["upper_arm"])
        self.a2 = float(geo["forearm"])
        self.t = float(geo["tool"])
        self.servo = geo["servo"]
        self.measured = bool(geo.get("measured", False))

    @classmethod
    def from_config(cls, path="config.json"):
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f)["geometry"])

    # ---------- joint angles <-> servo angles ----------
    def to_servos(self, j):
        return [self.servo[k]["center"] + self.servo[k]["sign"] * (j[k] - UPRIGHT[k]) for k in JOINTS]

    def to_joints(self, servos):
        return {k: UPRIGHT[k] + (servos[i] - self.servo[k]["center"]) * self.servo[k]["sign"]
                for i, k in enumerate(JOINTS)}

    def upright(self):
        """The servo angles of the straight-up pose (used as home)."""
        return self.to_servos(dict(UPRIGHT))

    # ---------- forward kinematics: servo angles -> gripper tip position ----------
    def tip(self, servos):
        j = self.to_joints(servos)
        q1, q2, q3 = (math.radians(j[k]) for k in ("shoulder", "elbow", "wrist_pitch"))
        r = self.a1 * math.cos(q1) + self.a2 * math.cos(q1 + q2) + self.t * math.cos(q1 + q2 + q3)
        z = self.h + self.a1 * math.sin(q1) + self.a2 * math.sin(q1 + q2) + self.t * math.sin(q1 + q2 + q3)
        b = math.radians(j["base"])
        return r * math.cos(b), r * math.sin(b), z

    # ---------- inverse kinematics: position -> servo angles ----------
    def solve(self, x, y, z, grasp_angle=0.0):
        """
        x, y, z: where the gripper tip must go (cm).
        grasp_angle: the direction (degrees, from the x axis, towards y) along which the jaws must close.
        Returns the 5 servo angles [base, shoulder, elbow, wrist_pitch, wrist_roll]. Raises Unreachable.
        """
        r = math.hypot(x, y)
        base = math.degrees(math.atan2(y, x))
        roll = _norm90(grasp_angle - base)  # at roll 0 the jaws close along the reach direction
        why = "too far or too close"
        for tilt in TILTS:
            p = math.radians(tilt)
            wr = r - self.t * math.cos(p)            # wrist point, relative to the shoulder pivot
            wz = z - self.t * math.sin(p) - self.h
            d2 = wr * wr + wz * wz
            c2 = (d2 - self.a1 ** 2 - self.a2 ** 2) / (2 * self.a1 * self.a2)
            if not -1.0 <= c2 <= 1.0:
                continue
            q2 = -math.acos(c2)                      # elbow up: the forearm bends downwards
            q1 = math.atan2(wz, wr) - math.atan2(self.a2 * math.sin(q2), self.a1 + self.a2 * math.cos(q2))
            q3 = p - q1 - q2
            j = {"base": base, "shoulder": math.degrees(q1), "elbow": math.degrees(q2),
                 "wrist_pitch": math.degrees(q3), "wrist_roll": roll}
            s = self.to_servos(j)
            bad = [JOINTS[i] for i, v in enumerate(s) if not LIMITS[i][0] <= v <= LIMITS[i][1]]
            if not bad:
                return [round(v, 1) for v in s]
            why = "a joint would pass its limit: " + ", ".join(bad)
        raise Unreachable(f"Cannot reach x={x:.1f} y={y:.1f} z={z:.1f} cm ({why})")

    def reachable(self, x, y, z, grasp_angle=0.0):
        try:
            self.solve(x, y, z, grasp_angle)
            return True
        except Unreachable:
            return False


def reach_map(kin, cfg, path="reach_map.png"):
    """Top view: green where the arm can pick (gripper down at pick height). Marks the bins and the calibration marks."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cp = cfg["camera_pick"]
    reach = kin.a1 + kin.a2 + kin.t + 2
    pts_ok, pts_tilt = [], []
    n = 80
    for i in range(n + 1):
        for k in range(n + 1):
            x = -reach + 2 * reach * i / n
            y = -reach + 2 * reach * k / n
            try:
                s = kin.solve(x, y, cp["pick_z"])
            except Unreachable:
                continue
            j = kin.to_joints(s)
            down = abs(j["shoulder"] + j["elbow"] + j["wrist_pitch"] + 90) < 1
            (pts_ok if down else pts_tilt).append((x, y))
    fig, ax = plt.subplots(figsize=(7, 7))
    if pts_ok:
        ax.scatter(*zip(*pts_ok), s=12, c="#23744a", label="reachable, gripper straight down")
    if pts_tilt:
        ax.scatter(*zip(*pts_tilt), s=12, c="#e0a030", label="reachable, gripper tilted")
    for name, (bx, by) in cp["bin_xy"].items():
        ok = kin.reachable(bx, by, cp["drop_z"])
        ax.plot(bx, by, "s", ms=14, mfc="none", mec="#1d1f24" if ok else "#b3261e", mew=2)
        ax.annotate(name + ("" if ok else " (NOT reachable)"), (bx, by), xytext=(8, 8), textcoords="offset points")
    mx, my = zip(*(cp["calib_marks"] + cp["calib_marks"][:1]))
    ax.plot(mx, my, "--", c="#bf4520", label="calibration marks (camera area)")
    ax.plot(0, 0, "ko", ms=10)
    ax.annotate("ARM", (0, 0), xytext=(8, -14), textcoords="offset points")
    ax.annotate("", xy=(8, 0), xytext=(0, 0), arrowprops=dict(arrowstyle="->", lw=2))
    ax.set_xlabel("x: forward (cm)")
    ax.set_ylabel("y: left (cm)")
    ax.set_title(f"Where the arm can pick (z = {cp['pick_z']} cm)" + ("" if kin.measured else "  [PLACEHOLDER lengths]"))
    ax.set_aspect("equal")
    ax.grid(alpha=.3)
    ax.legend(loc="lower left", fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    return path


def main():
    ap = argparse.ArgumentParser(description="Point (cm) -> servo angles")
    ap.add_argument("coords", nargs="*", type=float, help="x y [z] [grasp angle]")
    ap.add_argument("--map", action="store_true", help="save reach_map.png")
    ap.add_argument("--config", default="config.json")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        cfg = json.load(f)
    kin = Kinematics(cfg["geometry"])
    if not kin.measured:
        print("Note: the arm lengths in config.json are placeholders (geometry.measured = false).")
    if args.map:
        print("Saved", reach_map(kin, cfg))
        return
    if len(args.coords) < 2:
        ap.error("give at least x and y")
    x, y = args.coords[:2]
    z = args.coords[2] if len(args.coords) > 2 else cfg["camera_pick"]["pick_z"]
    g = args.coords[3] if len(args.coords) > 3 else 0.0
    try:
        s = kin.solve(x, y, z, g)
    except Unreachable as e:
        raise SystemExit(str(e))
    print("servo angles [base, shoulder, elbow, wrist_pitch, wrist_roll]:", s)
    print("check (tip position from these angles): x=%.2f y=%.2f z=%.2f" % kin.tip(s))


if __name__ == "__main__":
    main()
