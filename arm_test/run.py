"""
arm_test/run.py: a quick test of the arm's movement logic. Works without any hardware.

1) Installs pyserial if it is missing (if the install fails, it carries on in simulation).
2) Looks for the Arduino. If it is not found, it runs in simulation and prints every command it would send.
3) Zeroes X (base) and Y (shoulder) at the angles in config.json, then makes simple base and
   shoulder moves, checks each one and prints PASS/FAIL.

Run:  start.bat   or   python run.py   (--sim forces simulation, --port COM3 sets the port)
Uses arm.py and config.json from the same folder if present, otherwise from the parent (project) folder.
"""
import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE_SWING = 30      # degrees left and right of zero
SHOULDER_SWING = 20  # degrees around zero

sys.stdout.reconfigure(errors="replace")  # never crash on characters the cmd window cannot show
sys.path[:0] = [str(HERE), str(HERE.parent)]


def find(name):
    for d in (HERE, HERE.parent):
        if (d / name).exists():
            return d / name
    raise SystemExit(f"{name} not found next to run.py or in its parent folder.")


def ensure_pyserial():
    if importlib.util.find_spec("serial"):
        return True
    print("First run: installing pyserial ...")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "pyserial"])
        importlib.invalidate_caches()
        return True
    except Exception as e:
        print(f"Could not install pyserial ({e}). Continuing in simulation only.")
        return False


def find_arduino():
    from serial.tools import list_ports
    for p in list_ports.comports():
        text = f"{p.description} {p.manufacturer or ''}".lower()
        if any(k in text for k in ("arduino", "ch340", "ch341", "usb-serial", "wch")):
            return p.device
    return None


def open_arm(args, have_serial):
    from arm import Arm, ArmError
    port = args.port
    if not args.sim and not port and have_serial:
        port = find_arduino()
        if port and input(f"Arduino found on {port}. Move the REAL arm? [y/N] ").strip().lower() != "y":
            port = None
    if port and not args.sim:
        try:
            arm = Arm(port=port, poses_path=str(HERE / "unused_poses.json"))
            print(f"Mode: REAL arm on {port}")
            return arm, False
        except Exception as e:  # port busy, or the sketch is not uploaded to the Arduino
            print(f"Could not talk to the arm on {port} ({e}). Falling back to simulation.")
    print("Mode: SIMULATION (no arm connected). Commands below are what would be sent.")
    return Arm(dry_run=True, poses_path=str(HERE / "unused_poses.json")), True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", action="store_true", help="force simulation")
    ap.add_argument("--port", help="serial port, e.g. COM3")
    args = ap.parse_args()

    have_serial = ensure_pyserial()
    import arm as armlib

    cfg = json.loads(find("config.json").read_text(encoding="utf-8"))
    zero = cfg.get("zero", {"x": 90, "y": 90})
    zx, zy = float(zero["x"]), float(zero["y"])
    arm, sim = open_arm(args, have_serial)

    # Print every command sent to the Arduino (real or simulated)
    send = arm.ser.write
    arm.ser.write = lambda data: (print(f"    -> {data.decode().strip()}"), send(data))[1]

    results = []

    def step(name, fn, ch=None, want=None):
        print(f"\n{name}")
        try:
            fn()
            if ch is not None:
                got = arm.state()[ch]
                ok = abs(got - want) <= 1.0
                print(f"    joint {ch} at {got:.1f} (expected {want:.1f})")
            else:
                ok = True
        except armlib.ArmError as e:
            ok = False
            print(f"    error: {e}")
        print("    PASS" if ok else "    FAIL")
        results.append((name, ok))

    def clamp(ch, deg):
        return armlib.Arm._clamp([deg if i == ch else 90 for i in range(6)])[ch]

    print(f"\nZero angles from config.json: X (base) = {zx}, Y (shoulder) = {zy}")
    step("Set slow speed", lambda: arm.set_speed(0.5))
    step("Zero Y (shoulder) then X (base)", lambda: arm.zero_axes(zx, zy))
    for label, ch, target in (
        (f"Base left  {BASE_SWING} deg", 0, zx - BASE_SWING),
        (f"Base right {BASE_SWING} deg", 0, zx + BASE_SWING),
        ("Base back to zero", 0, zx),
        (f"Shoulder -{SHOULDER_SWING} deg", 1, zy - SHOULDER_SWING),
        (f"Shoulder +{SHOULDER_SWING} deg", 1, zy + SHOULDER_SWING),
        ("Shoulder back to zero", 1, zy),
    ):
        want = clamp(ch, target)
        step(label, lambda ch=ch, want=want: arm.move_joint(ch, want), ch, want)

    # Safety limits: calculation only, no movement, so it is safe on the real arm too
    lo, hi = armlib.LIMITS[1]
    print(f"\nSafety limit check (no movement): shoulder limits {lo}..{hi}")
    ok = clamp(1, lo - 30) == lo and clamp(1, hi + 30) == hi
    print(f"    {lo - 30} -> {clamp(1, lo - 30)}, {hi + 30} -> {clamp(1, hi + 30)}")
    print("    PASS" if ok else "    FAIL")
    results.append(("Safety limits", ok))

    arm.close()
    passed = sum(ok for _, ok in results)
    print(f"\n{'=' * 40}\n{passed}/{len(results)} checks passed ({'simulation' if sim else 'real arm'})")
    for name, ok in results:
        if not ok:
            print(f"  FAILED: {name}")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
