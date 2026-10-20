"""
arm.py: التحكم بالذراع من الحاسوب عبر USB.

- يرسل أوامر نصية إلى برنامج الأردوينو (arm_controller.ino).
- ينفّذ الالتقاط والوضع بالتنقل بين "أوضاع" محفوظة (poses.json) تعلّمها بنفسك
  بأداة teach.py، فلا تحتاج حساب الحركة العكسية في هذه المرحلة.
- وضع المحاكاة (dry_run=True) يعمل بدون عتاد لاختبار المنطق.
"""
import json
import os
import time
from collections import deque

JOINTS = ["base", "shoulder", "elbow", "wrist_pitch", "wrist_roll", "gripper"]

# نفس حدود البرنامج في الأردوينو (طبقة أمان ثانية). عدّلها بعد المعايرة.
LIMITS = [(0, 180), (15, 165), (0, 180), (0, 180), (0, 180), (20, 120)]

REQUIRED_POSES = ["home", "above_pick", "pick"]


class ArmError(RuntimeError):
    pass


class FakeSerial:
    """يحاكي الأردوينو: يرد OK ثم DONE، بدون أي عتاد."""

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
                 dry_run=False, timeout=20.0):
        self.timeout = timeout
        self.poses_path = poses_path
        self.dry_run = dry_run or port is None
        if self.dry_run:
            self.ser = FakeSerial()
        else:
            import serial  # pip install pyserial
            self.ser = serial.Serial(port, baud, timeout=1)
            time.sleep(2.0)  # الأردوينو يعيد التشغيل عند فتح المنفذ
            self.ser.reset_input_buffer()
        self.data = self._load_poses()
        self.ping()

    # ---------- الأوضاع المحفوظة ----------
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

    # ---------- الاتصال ----------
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
        raise ArmError(f"لا رد على الأمر {line!r} (تحقق من المنفذ والكابل)")

    def _wait_done(self):
        deadline = time.time() + self.timeout
        while time.time() < deadline:
            if self._readline() == "DONE":
                return
        raise ArmError("انتهت مهلة انتظار وصول الذراع")

    def ping(self):
        self._send("PING")

    # ---------- الحركة ----------
    @staticmethod
    def _clamp(angles):
        out = []
        for a, (lo, hi) in zip(angles, LIMITS):
            out.append(max(lo, min(hi, float(a))))
        return out

    def pose(self, angles, wait=True):
        if len(angles) != 6:
            raise ArmError("يجب إعطاء 6 زوايا")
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
        """اذهب إلى وضع محفوظ. gripper: يفرض زاوية المقبض (كي لا يفتح أثناء الحمل)."""
        poses = self.data["poses"]
        if name not in poses:
            raise ArmError(f"الوضع '{name}' غير محفوظ. استخدم teach.py لتعليمه")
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

    # ---------- المهمة الرئيسية ----------
    def pick_and_place(self, bin_name):
        """التقط الجسم من نقطة الالتقاط وضعه في الصندوق المطلوب (stop-and-pick)."""
        g_open = self.data["gripper_open"]
        g_close = self.data["gripper_close"]
        self.goto("above_pick", gripper=g_open)
        self.goto("pick", gripper=g_open)
        self.close_gripper()
        time.sleep(0.3)
        self.goto("above_pick", gripper=g_close)   # ارفع قبل أن تتحرك جانباً
        self.goto(bin_name, gripper=g_close)
        self.open_gripper()
        time.sleep(0.2)
        self.goto("home", gripper=g_open)

    def close(self):
        try:
            self.ser.close()
        except Exception:
            pass
