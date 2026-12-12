"""
run.py: the single entry point for the sorting line.

1) Installs any missing libraries from requirements.txt automatically.
2) Zeroes the arm's two axes, X (base) and Y (shoulder). If zeroing fails, it stops here.
3) Only after zeroing succeeds does it start the main program (main.py) with the same arm.

Accepts the same options as main.py. Examples:
  python run.py --dry-run --demo                 # no hardware
  python run.py                                   # finds the Arduino automatically
  python run.py --port COM3 --vision laptop --agent claude
The zero angles are in config.json under "zero" (90 and 90 by default).
"""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# pip package name -> Python import name
IMPORT_NAME = {"pyserial": "serial", "opencv-python": "cv2"}


def install_requirements():
    reqs = [l.strip() for l in (HERE / "requirements.txt").read_text().splitlines()
            if l.strip() and not l.startswith("#")]
    missing = [r for r in reqs if importlib.util.find_spec(IMPORT_NAME.get(r, r)) is None]
    if not missing:
        print("[1/3] Libraries are installed.")
        return
    print(f"[1/3] Installing missing libraries: {' '.join(missing)}")
    subprocess.check_call([sys.executable, "-m", "pip", "install", *missing])
    importlib.invalidate_caches()


def find_arduino():
    """The first port that looks like an Arduino (original Uno or a CH340 clone), otherwise None."""
    from serial.tools import list_ports
    for p in list_ports.comports():
        text = f"{p.description} {p.manufacturer or ''}".lower()
        if any(k in text for k in ("arduino", "ch340", "ch341", "usb-serial", "wch")):
            return p.device
    return None


def main():
    os.chdir(HERE)  # the paths in config.json (vault, poses) are relative to the project folder
    install_requirements()

    sys.path.insert(0, str(HERE))
    import main as app  # after installing, because main imports the libraries
    from arm import Arm, ArmError

    args = app.build_parser().parse_args()
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))

    if not args.dry_run and not args.port:
        args.port = find_arduino()
        if not args.port:
            raise SystemExit("Arduino not found. Connect it or give the port (--port COM3), or try --dry-run.")
        print(f"      Arduino on {args.port}")

    zero = cfg.get("zero", {"x": 90, "y": 90})
    print(f"[2/3] Zeroing the axes: Y (shoulder) -> {zero['y']}, then X (base) -> {zero['x']}")
    arm = Arm(port=args.port, dry_run=args.dry_run, poses_path=cfg["poses"])
    try:
        arm.set_speed(0.5)  # slowly: the arm's position at start-up is unknown
        x, y = arm.zero_axes(zero["x"], zero["y"])
        arm.set_speed(1.0)
    except ArmError as e:
        arm.stop()
        arm.close()
        raise SystemExit(f"Stopped: {e}. The main program will not start.")
    print(f"      Done: X = {x:.1f}  Y = {y:.1f}")

    print("[3/3] Starting the main program")
    app.main(args, arm)


if __name__ == "__main__":
    main()
