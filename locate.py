"""
locate.py: finds the item on the belt with the camera and gives its position in cm, in the arm's coordinates.

How it works:
  1. Background: an image of the empty belt is saved once (key b).
  2. Every new image is compared with the background: whatever is different is the item.
  3. The item's outline gives its centre and its rotation in pixels.
  4. The calibration (4 marks clicked once) turns pixels into cm (a homography).

Run:
  python locate.py calibrate --camera 1    # once: click the 4 marks, then b with the belt empty
  python locate.py --camera 1              # live view: shows x, y in cm and whether the arm can reach it

Keys in the windows: b = save the empty belt as background, u = undo the last click, q = quit.
The camera and the marks must not move after calibrating. If one moves, calibrate again.
"""
import argparse
import json
import math
import os
import sys
from dataclasses import dataclass

import cv2
import numpy as np

CALIB_PATH = "camera_calib.json"
BACKGROUND_PATH = "background.png"


@dataclass
class Detection:
    x: float              # cm, forward
    y: float              # cm, left
    grasp_angle: float    # degrees: direction along which the jaws must close (the item's short side)
    width: float          # cm, short side (what the gripper must open over)
    length: float         # cm, long side
    center_px: tuple
    box_px: np.ndarray    # the 4 corners in pixels, for drawing
    crop: np.ndarray      # image of the item only, for the classifier
    clipped: bool = False # True if the item crosses the marks' border: its position is not reliable


def _norm90(a):
    a = (a + 90.0) % 180.0 - 90.0
    return 90.0 if a == -90.0 else a


def open_camera(index):
    backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
    cap = cv2.VideoCapture(index, backend)
    if not cap.isOpened():
        raise SystemExit(f"Could not open camera {index}. Try --camera 0, 1 or 2.")
    for _ in range(10):  # the first images are dark while the camera adjusts
        cap.read()
    return cap


class Locator:
    def __init__(self, calib_path=CALIB_PATH, background_path=BACKGROUND_PATH,
                 min_area_px=600, diff_threshold=40):
        if not os.path.exists(calib_path):
            raise SystemExit(f"{calib_path} not found. Run first:  python locate.py calibrate --camera N")
        with open(calib_path, encoding="utf-8") as f:
            c = json.load(f)
        self.H = np.array(c["H"], dtype=np.float64)          # pixel -> cm
        self.Hinv = np.linalg.inv(self.H)                     # cm -> pixel
        self.roi = np.array(c["marks_px"], dtype=np.int32)    # only look inside the marks
        self.min_area = min_area_px
        self.thresh = diff_threshold
        self.background_path = background_path
        self.background = cv2.imread(background_path) if os.path.exists(background_path) else None

    def set_background(self, frame):
        self.background = cv2.GaussianBlur(frame, (5, 5), 0)
        cv2.imwrite(self.background_path, self.background)

    def to_cm(self, pts_px):
        pts = np.asarray(pts_px, dtype=np.float64).reshape(-1, 1, 2)
        return cv2.perspectiveTransform(pts, self.H).reshape(-1, 2)

    def to_px(self, pts_cm):
        pts = np.asarray(pts_cm, dtype=np.float64).reshape(-1, 1, 2)
        return cv2.perspectiveTransform(pts, self.Hinv).reshape(-1, 2)

    def mask(self, frame):
        """White where the image differs from the empty belt, inside the marks."""
        if self.background is None:
            raise RuntimeError("No background yet: press b with the belt empty")
        blur = cv2.GaussianBlur(frame, (5, 5), 0)
        diff = cv2.absdiff(blur, self.background).max(axis=2)   # the strongest of the 3 colours
        _, m = cv2.threshold(diff, self.thresh, 255, cv2.THRESH_BINARY)
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, k)    # removes noise dots
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, k)   # fills small holes in the item
        roi = np.zeros_like(m)
        cv2.fillPoly(roi, [self.roi], 255)
        return cv2.bitwise_and(m, roi)

    def find(self, frame):
        """The biggest item on the belt as a Detection, or None."""
        m = self.mask(frame)
        contours, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        contours = [c for c in contours if cv2.contourArea(c) >= self.min_area]
        if not contours:
            return None
        c = max(contours, key=cv2.contourArea)
        # Fit the tightest rotated box in cm, not in pixels: the camera's perspective bends angles in pixels
        outline_cm = self.to_cm(c.reshape(-1, 2)).astype(np.float32)
        box_cm = cv2.boxPoints(cv2.minAreaRect(outline_cm)).astype(np.float64)
        box_px = self.to_px(box_cm)
        cx, cy = box_cm.mean(axis=0)
        e1, e2 = box_cm[1] - box_cm[0], box_cm[2] - box_cm[1]  # the two sides, in cm
        l1, l2 = np.linalg.norm(e1), np.linalg.norm(e2)
        short, width, length = (e1, l1, l2) if l1 <= l2 else (e2, l2, l1)
        grasp = _norm90(math.degrees(math.atan2(short[1], short[0])))
        x, y, w, h = cv2.boundingRect(c)
        pad = 10
        crop = frame[max(0, y - pad):y + h + pad, max(0, x - pad):x + w + pad].copy()
        mom = cv2.moments(c)
        center_px = (mom["m10"] / mom["m00"], mom["m01"] / mom["m00"])
        roi = self.roi.reshape(-1, 1, 2).astype(np.float32)
        clipped = any(cv2.pointPolygonTest(roi, (float(px), float(py)), True) < 4 for px, py in c.reshape(-1, 2))
        return Detection(float(cx), float(cy), grasp, float(width), float(length), center_px, box_px, crop, clipped)

    def draw(self, frame, det, extra=""):
        view = frame.copy()
        cv2.polylines(view, [self.roi], True, (32, 69, 191), 2)
        if det is not None:
            cv2.polylines(view, [det.box_px.astype(np.int32)], True, (0, 255, 0), 2)
            cx, cy = map(int, det.center_px)
            cv2.circle(view, (cx, cy), 5, (0, 0, 255), -1)
            # the line the jaws will close along
            a = math.radians(det.grasp_angle)
            p = self.to_px([[det.x - math.cos(a) * det.width / 2, det.y - math.sin(a) * det.width / 2],
                            [det.x + math.cos(a) * det.width / 2, det.y + math.sin(a) * det.width / 2]])
            cv2.line(view, tuple(map(int, p[0])), tuple(map(int, p[1])), (0, 0, 255), 2)
            txt = f"x={det.x:.1f} y={det.y:.1f} cm  angle={det.grasp_angle:.0f}  width={det.width:.1f} cm"
            cv2.putText(view, txt, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 0), 2)
        elif self.background is None:
            cv2.putText(view, "Empty the belt and press b", (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        if extra:
            cv2.putText(view, extra, (10, 56), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2)
        return view


# ---------- calibration ----------
def calibrate(cap, marks_cm, calib_path=CALIB_PATH, background_path=BACKGROUND_PATH):
    clicks = []
    win = "calibrate: click the marks in order"

    def on_mouse(event, x, y, *_):
        if event == cv2.EVENT_LBUTTONDOWN and len(clicks) < len(marks_cm):
            clicks.append((x, y))

    cv2.namedWindow(win)
    cv2.setMouseCallback(win, on_mouse)
    print("Click the marks in this order (cm from the arm):")
    for i, m in enumerate(marks_cm, 1):
        print(f"  {i}: x={m[0]}  y={m[1]}")
    print("u = undo a click, q = quit without saving.")
    H = None
    while True:
        ok, frame = cap.read()
        if not ok:
            raise SystemExit("The camera did not return an image")
        view = frame.copy()
        for i, p in enumerate(clicks):
            cv2.circle(view, p, 6, (0, 0, 255), -1)
            cv2.putText(view, str(i + 1), (p[0] + 8, p[1] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        if len(clicks) < len(marks_cm):
            nxt = marks_cm[len(clicks)]
            msg = f"Click mark {len(clicks) + 1}: x={nxt[0]} y={nxt[1]} cm"
        else:
            if H is None:
                H, _ = cv2.findHomography(np.float64(clicks), np.float64(marks_cm))
                back = cv2.perspectiveTransform(np.float64(clicks).reshape(-1, 1, 2), H).reshape(-1, 2)
                err = float(np.abs(back - np.float64(marks_cm)).max())
                print(f"Calibration done. Largest error at the marks: {err:.2f} cm")
            cv2.polylines(view, [np.int32(clicks)], True, (32, 69, 191), 2)
            msg = "Remove everything from the belt, then press b"
        cv2.putText(view, msg, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2)
        cv2.imshow(win, view)
        key = cv2.waitKey(30) & 0xFF
        if key == ord("q"):
            cv2.destroyWindow(win)
            return False
        if key == ord("u") and clicks:
            clicks.pop()
            H = None
        if key == ord("b") and H is not None:
            with open(calib_path, "w", encoding="utf-8") as f:
                json.dump({"H": H.tolist(), "marks_px": clicks, "marks_cm": marks_cm}, f, indent=2)
            cv2.imwrite(background_path, cv2.GaussianBlur(frame, (5, 5), 0))
            print(f"Saved {calib_path} and {background_path}")
            cv2.destroyWindow(win)
            return True


def live(cap, loc, kin=None, cfg=None):
    print("Put an item inside the marks. b = new background (belt empty), q = quit.")
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        det = loc.find(frame) if loc.background is not None else None
        extra = ""
        if det is not None and kin is not None:
            from kinematics import Unreachable
            try:
                s = kin.solve(det.x, det.y, cfg["pick_z"], det.grasp_angle)
                extra = "reachable, servos " + " ".join(f"{v:.0f}" for v in s)
            except Unreachable:
                extra = "NOT reachable by the arm"
            if det.width > cfg["max_grip_width"]:
                extra += "  | too wide for the gripper"
        cv2.imshow("locate", loc.draw(frame, det, extra))
        key = cv2.waitKey(30) & 0xFF
        if key == ord("q"):
            break
        if key == ord("b"):
            loc.set_background(frame)
            print("New background saved")
    cv2.destroyAllWindows()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", nargs="?", choices=["live", "calibrate"], default="live")
    ap.add_argument("--camera", type=int)
    ap.add_argument("--config", default="config.json")
    args = ap.parse_args()
    with open(args.config, encoding="utf-8") as f:
        cfg = json.load(f)
    cp = cfg["camera_pick"]
    cap = open_camera(cp["camera"] if args.camera is None else args.camera)
    try:
        if args.mode == "calibrate":
            calibrate(cap, cp["calib_marks"])
            return
        from kinematics import Kinematics
        loc = Locator(min_area_px=cp["min_area_px"], diff_threshold=cp["diff_threshold"])
        live(cap, loc, Kinematics(cfg["geometry"]), cp)
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
