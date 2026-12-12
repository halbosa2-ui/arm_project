"""
test_pipeline.py: checks the whole camera -> position -> angles -> arm chain without any hardware.

It draws fake camera images of the belt with items at KNOWN positions, runs the real code on them
(locate.py, kinematics.py, main.camera_loop with a simulated arm), and measures where the gripper
tip really ends up compared with where the item really was.

Run:  python test_pipeline.py
"""
import json
import math
import os
import random
import sys
import tempfile

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from arm import Arm                      # noqa: E402
from kinematics import Kinematics        # noqa: E402

with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
    CFG = json.load(f)
CP = CFG["camera_pick"]
KIN = Kinematics(CFG["geometry"])

# A pretend camera: where the 4 marks appear in a 640x480 image (slightly tilted view)
MARKS_PX = [[520, 420], [500, 70], [140, 70], [120, 420]]
H_CM_TO_PX, _ = cv2.findHomography(np.float64(CP["calib_marks"]), np.float64(MARKS_PX))
RNG = np.random.default_rng(1)
BELT = np.clip(RNG.normal(70, 6, (480, 640, 3)), 0, 255).astype(np.uint8)  # dark textured belt


def to_px(pts_cm):
    return cv2.perspectiveTransform(np.float64(pts_cm).reshape(-1, 1, 2), H_CM_TO_PX).reshape(-1, 2)


def scene(items):
    """Camera image with rectangles at (x, y, angle of the long side, width, length) in cm."""
    img = BELT.copy()
    for x, y, a, w, l in items:
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        corners = [(x + dx * ca - dy * sa, y + dx * sa + dy * ca)
                   for dx, dy in ((-l / 2, -w / 2), (l / 2, -w / 2), (l / 2, w / 2), (-l / 2, w / 2))]
        cv2.fillPoly(img, [np.int32(np.round(to_px(corners)))], (40, 160, 230))
    noise = RNG.normal(0, 4, img.shape)
    return np.clip(img + noise, 0, 255).astype(np.uint8)


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""))
    if not ok:
        check.failed += 1


check.failed = 0


def test_kinematics():
    worst = 0.0
    n = 0
    for _ in range(300):
        x, y, z = random.uniform(10, 24), random.uniform(-10, 10), random.uniform(1, 10)
        if not KIN.reachable(x, y, z):
            continue
        tx, ty, tz = KIN.tip(KIN.solve(x, y, z, random.uniform(-90, 90)))
        worst = max(worst, math.dist((x, y, z), (tx, ty, tz)))
        n += 1
    check("kinematics: angles bring the tip back to the asked point", n > 100 and worst < 0.15,
          f"{n} points, worst error {worst:.3f} cm")


def test_locate(tmp):
    from locate import Locator
    calib = os.path.join(tmp, "camera_calib.json")
    H_px_to_cm, _ = cv2.findHomography(np.float64(MARKS_PX), np.float64(CP["calib_marks"]))
    with open(calib, "w") as f:
        json.dump({"H": H_px_to_cm.tolist(), "marks_px": MARKS_PX, "marks_cm": CP["calib_marks"]}, f)
    loc = Locator(calib, os.path.join(tmp, "background.png"), CP["min_area_px"], CP["diff_threshold"])
    loc.set_background(scene([]))
    check("locate: empty belt -> nothing found", loc.find(scene([])) is None)
    worst_pos, worst_ang, worst_w = 0.0, 0.0, 0.0
    for _ in range(40):
        x, y = random.uniform(16, 20), random.uniform(-5, 5)
        a, w, l = random.uniform(-90, 90), random.uniform(2, 4), random.uniform(5, 8)
        d = loc.find(scene([(x, y, a, w, l)]))
        if d is None or d.clipped:
            check("locate: item found inside the marks", False, f"item at {x:.1f},{y:.1f}")
            continue
        worst_pos = max(worst_pos, math.hypot(d.x - x, d.y - y))
        want = ((a + 90) + 90) % 180 - 90       # jaws close across the long side
        worst_ang = max(worst_ang, abs(((d.grasp_angle - want) + 90) % 180 - 90))
        worst_w = max(worst_w, abs(d.width - w))
    check("locate: position in cm", worst_pos < 0.3, f"worst error {worst_pos:.2f} cm")
    check("locate: grasp angle", worst_ang < 4, f"worst error {worst_ang:.1f} deg")
    check("locate: item width", worst_w < 0.4, f"worst error {worst_w:.2f} cm")
    d = loc.find(scene([(18, 9.5, 0, 3, 6)]))     # sticks out past the marks at y = 10
    check("locate: item crossing the marks is flagged", d is not None and d.clipped)


class FakeVision:
    """Plays a list of camera images, then stops the loop. classify() always says class A."""

    def __init__(self, frames):
        self.frames = list(frames)

    def read(self):
        if not self.frames:
            raise StopIteration
        return self.frames.pop(0)

    def classify(self, crop):
        return {"top": [("A", 0.95)], "image_id": "test.jpg"}


def test_full_loop(tmp):
    """Real main.camera_loop with a simulated arm: does the gripper go down onto the real item?"""
    import main as app
    from agent import OfflineAgent
    from vault import Vault

    cv2.imshow = lambda *a, **k: None       # no windows during the test
    cv2.waitKey = lambda *a, **k: -1
    app.time.time = iter(i * 0.1 for i in range(10 ** 6)).__next__   # each image = 0.1 s

    item = (19.0, 4.0, 30.0, 3.0, 6.0)
    frames = [scene([])] * 3 + [scene([item])] * 15 + [scene([])] * 3
    arm = Arm(dry_run=True, poses_path=os.path.join(tmp, "poses.json"), kin=KIN)
    cfg = dict(CFG, vault=os.path.join(tmp, "vault"))
    try:
        app.camera_loop(FakeVision(frames), cfg, Vault(cfg["vault"]), OfflineAgent(), arm)
    except StopIteration:
        pass
    poses = [[float(v) for v in l.split()[1:]] for l in arm.ser.log if l.startswith("POSE")]
    check("full loop: the arm picked exactly once", len(poses) == 5, f"{len(poses)} POSE commands")
    if len(poses) == 5:
        tip = KIN.tip(poses[1][:5])          # the second move is "down onto the item"
        err = math.dist(tip, (item[0], item[1], CP["pick_z"]))
        check("full loop: gripper tip lands on the item", err < 0.4, f"{err:.2f} cm from the real item")
        drop = KIN.tip(poses[3][:5])
        bx, by = CP["bin_xy"]["bin_A"]
        check("full loop: class A dropped above box A", math.dist(drop[:2], (bx, by)) < 0.3)
        check("full loop: gripper closed while carrying", poses[3][5] == arm.data["gripper_close"])


if __name__ == "__main__":
    random.seed(0)
    with tempfile.TemporaryDirectory() as tmp:
        cwd = os.getcwd()
        os.chdir(tmp)              # Locator in camera_loop reads camera_calib.json from here
        try:
            test_kinematics()
            test_locate(tmp)
            test_full_loop(tmp)
        finally:
            os.chdir(cwd)
    print("\nAll tests passed." if not check.failed else f"\n{check.failed} test(s) FAILED.")
    sys.exit(1 if check.failed else 0)
