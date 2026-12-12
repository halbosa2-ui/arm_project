"""
arm.py: controls the arm from the computer over USB.

- Sends text commands to the Arduino program (arm_controller.ino).
- pick_at(): camera-guided picking. The item's position (cm) comes from locate.py, and
  kinematics.py computes the servo angles. Nothing is taught by hand.
- pick_and_place(): the old method, between saved poses (poses.json). Kept for comparison.
- Simulation mode (dry_run=True) works without hardware, to test the logic.
"""
import json
import os
import time
from collections import deque

JOINTS = ["base", "shoulder", "elbow", "wrist_pitch", "wrist_roll", "gripper"]

# Same limits as the Arduino program (a second safety layer). Adjust them after calibration.
LIMITS = [(0, 180), (15, 165), (0, 180), (0, 180), (0, 180), (20, 120)]

REQUIRED_POSES = ["home", "above_pick", "pick"]


class ArmError(RuntimeError):
    pass


class FakeSerial:
    """Simulates the Arduino: replies OK then DONE, with no hardware."""

    def __init__(self):
        self.cur = [90.0, 90.0, 90.0, 90.0, 90.0, 60.0]
        self._out = deque([b"READY\n"])
        self.log = []

    def write(self, data):
        line = data.decode().strip()
        self.log.append(line)
        parts = line.split()
        if not parts:
            return
        cmd = parts[0].upper()
        if cmd == "PING":
            self._out.append(b"OK PONG\n")
        elif cmd == "MOVE":
            self.cur[int(parts[1])] = float(parts[2])
            self._out += [b"OK\n", b"DONE\n"]
        elif cmd == "POSE":
            self.cur = [float(v) for v in parts[1:7]]
            self._out += [b"OK\n", b"DONE\n"]
        elif cmd == "STATE":
            self._out.append(("STATE " + " ".join(f"{v:.1f}" for v in self.cur) + "\n").encode())
        elif cmd in ("SPEED", "HOME", "STOP"):
            self._out.append(b"OK\n")
            if cmd == "HOME":
                self.cur = [90.0, 90.0, 90.0, 90.0, 90.0, 60.0]
                self._out.append(b"DONE\n")
        else:
            self._out.append(b"ERR unknown command\n")

    def readline(self):
        return self._out.popleft() if self._out else b""

    def reset_input_buffer(self):
        pass

    def close(self):
        pass


def _default_dry_poses():
    base = [90, 90, 90, 90, 90, 60]
    poses = {
        "home": base,
        "above_pick": [90, 70, 100, 100, 90, 60],
        "pick": [90, 55, 110, 110, 90, 60],
    }
    for i, name in enumerate(["bin_A", "bin_B", "bin_C", "bin_D"]):
        poses[name] = [30 + i * 40, 80, 100, 100, 90, 60]
    return {"gripper_open": 60, "gripper_close": 100, "poses": poses}


class Arm:
    def __init__(self, port=None, baud=115200, poses_path="poses.json",
                 dry_run=False, timeout=20.0, kin=None):
        self.timeout = timeout
        self.kin = kin  # kinematics.Kinematics, needed for pick_at
        self.poses_path = poses_path
        self.dry_run = dry_run or port is None
        if self.dry_run:
            self.ser = FakeSerial()
        else:
            import serial  # pip install pyserial
            self.ser = serial.Serial(port, baud, timeout=1)
            time.sleep(2.0)  # the Arduino restarts when the port is opened
            self.ser.reset_input_buffer()
        self.data = self._load_poses()
        self.ping()

    # ---------- Saved poses ----------
    def _load_poses(self):
        if os.path.exists(self.poses_path):
            with open(self.poses_path, "r", encoding="utf-8") as f:
                return json.load(f)
        if self.dry_run:
            return _default_dry_poses()
        return {"gripper_open": 60, "gripper_close": 100, "poses": {}}

    def save_poses(self):
        with open(self.poses_path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def save_pose(self, name, angles=None):
        angles = angles or self.state()
        self.data["poses"][name] = [round(a, 1) for a in angles]
        self.save_poses()

    def missing_poses(self, bins):
        need = REQUIRED_POSES + list(bins)
        return [n for n in need if n not in self.data["poses"]]

    # ---------- Communication ----------
    def _readline(self):
        return self.ser.readline().decode(errors="ignore").strip()

    def _send(self, line):
        self.ser.write((line + "\n").encode())
        deadline = time.time() + 5
        while time.time() < deadline:
            resp = self._readline()
            if resp.startswith("OK") or resp.startswith("STATE"):
                return resp
            if resp.startswith("ERR"):
                raise ArmError(f"{line!r} -> {resp}")
        raise ArmError(f"No reply to the command {line!r} (check the port and the cable)")

    def _wait_done(self):
        deadline = time.time() + self.timeout
        while time.time() < deadline:
            if self._readline() == "DONE":
                return
        raise ArmError("Timed out waiting for the arm to arrive")

    def ping(self):
        self._send("PING")

    # ---------- Movement ----------
    @staticmethod
    def _clamp(angles):
        out = []
        for a, (lo, hi) in zip(angles, LIMITS):
            out.append(max(lo, min(hi, float(a))))
        return out

    def pose(self, angles, wait=True):
        if len(angles) != 6:
            raise ArmError("Exactly 6 angles are required")
        a = self._clamp(angles)
        self._send("POSE " + " ".join(f"{v:.1f}" for v in a))
        if wait:
            self._wait_done()

    def move_joint(self, ch, deg, wait=True):
        lo, hi = LIMITS[ch]
        self._send(f"MOVE {ch} {max(lo, min(hi, float(deg))):.1f}")
        if wait:
            self._wait_done()

    def goto(self, name, wait=True, gripper=None):
        """Go to a saved pose. gripper: forces the gripper angle (so it does not open while carrying)."""
        poses = self.data["poses"]
        if name not in poses:
            raise ArmError(f"Pose '{name}' is not saved. Use teach.py to teach it")
        angles = list(poses[name])
        if gripper is not None:
            angles[5] = gripper
        self.pose(angles, wait)

    def set_speed(self, v):
        self._send(f"SPEED {v}")

    def state(self):
        resp = self._send("STATE")
        return [float(x) for x in resp.split()[1:7]]

    def stop(self):
        self.ser.write(b"STOP\n")

    def open_gripper(self):
        self.move_joint(5, self.data["gripper_open"])

    def close_gripper(self):
        self.move_joint(5, self.data["gripper_close"])

    def home(self):
        self.goto("home")

    def zero_axes(self, x=90.0, y=90.0, tol=1.0):
        """Zero both axes: Y = shoulder (channel 1) first so the arm rises above the belt,
        then X = base (channel 0). The servos have no position sensor, so this checks that
        the Arduino really reached the requested angle (STATE) after DONE."""
        self.move_joint(1, y)
        self.move_joint(0, x)
        cur = self.state()
        for name, ch, want in (("X", 0, x), ("Y", 1, y)):
            want = self._clamp([want if i == ch else 90 for i in range(6)])[ch]
            if abs(cur[ch] - want) > tol:
                raise ArmError(f"Zeroing axis {name} failed: angle {cur[ch]:.1f} instead of {want:.1f}")
        return cur[0], cur[1]

    # ---------- Main task ----------
    def pick_and_place(self, bin_name):
        """Pick the object from the pick point and put it in the requested bin (stop-and-pick)."""
        g_open = self.data["gripper_open"]
        g_close = self.data["gripper_close"]
        self.goto("above_pick", gripper=g_open)
        self.goto("pick", gripper=g_open)
        self.close_gripper()
        time.sleep(0.3)
        self.goto("above_pick", gripper=g_close)   # lift before moving sideways
        self.goto(bin_name, gripper=g_close)
        self.open_gripper()
        time.sleep(0.2)
        self.goto("home", gripper=g_open)

    # ---------- Camera-guided picking ----------
    def _ik(self, x, y, z, grasp_angle=0.0):
        from kinematics import Unreachable
        if self.kin is None:
            raise ArmError("No arm geometry loaded (kin=None)")
        try:
            return self.kin.solve(x, y, z, grasp_angle)
        except Unreachable as e:
            raise ArmError(str(e))

    def move_to(self, x, y, z, grasp_angle=0.0, gripper=None):
        """Move the gripper tip to (x, y, z) cm. gripper: angle to hold (default: keep the current one)."""
        s = self._ik(x, y, z, grasp_angle)
        self.pose(s + [self.state()[5] if gripper is None else gripper])

    def upright(self, gripper=None):
        """The straight-up pose: the safe home, out of the camera's view."""
        self.pose(self.kin.upright() + [self.data["gripper_open"] if gripper is None else gripper])

    def pick_at(self, x, y, grasp_angle, drop_xy, pick_z=1.5, hover_z=8.0, drop_z=10.0):
        """
        Pick the item at (x, y) cm with the jaws closing along grasp_angle, and drop it above drop_xy.
        Every point is checked before the arm moves, so an unreachable item causes no movement at all.
        """
        g_open = self.data["gripper_open"]
        g_close = self.data["gripper_close"]
        hover = self._ik(x, y, hover_z, grasp_angle)
        down = self._ik(x, y, pick_z, grasp_angle)
        drop = self._ik(drop_xy[0], drop_xy[1], drop_z)
        self.pose(hover + [g_open])     # above the item, jaws open and turned to the item
        self.pose(down + [g_open])      # straight down
        self.close_gripper()
        time.sleep(0.3)
        self.pose(hover + [g_close])    # lift before moving sideways
        self.pose(drop + [g_close])     # above the box
        self.open_gripper()
        time.sleep(0.2)
        self.upright(g_open)

    def close(self):
        try:
            self.ser.close()
        except Exception:
            pass
