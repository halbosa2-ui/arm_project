"""
teach.py: calibration console. Move the arm with commands to find each servo's "center" and "sign"
(see camera_pick_guide.html), set the gripper's open/close angles, and test the computed
positions with "xyz". Picking positions are NOT taught here: the camera finds them.

Run on the hardware:   python teach.py --port COM3        (Windows)
Try without hardware:  python teach.py --dry-run

Tip: start at a slow speed (speed 0.5) and move in small steps (5 degrees).
"""
import argparse
import json

from arm import Arm, ArmError, JOINTS
from kinematics import Kinematics

HELP = """
Commands:
  up                           stand straight up (uses the "center" values in config.json)
  xyz <x> <y> [z] [angle]      move the gripper tip to a point in cm   example:  xyz 18 0 3
  j <joint 0-5> <+/-degrees>   move a joint relative      example:  j 1 +5
  m <joint 0-5> <angle>        move a joint to an angle   example:  m 0 90
  g open | g close             open / close the gripper
  save <name>                  save the current pose      example:  save pick
  go <name>                    go to a saved pose
  list                         show the saved poses
  show                         show the current angles
  gset open|close              save the current gripper angle as the open/close angle
  speed <0.2-5>                change the speed
  stop                         stop the movement
  q                            quit
Joints: """ + ", ".join(f"{i}={n}" for i, n in enumerate(JOINTS))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--poses", default="poses.json")
    ap.add_argument("--config", default="config.json")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        kin = Kinematics(json.load(f)["geometry"])
    arm = Arm(port=args.port, dry_run=args.dry_run, poses_path=args.poses, kin=kin)
    arm.set_speed(0.5)
    print(HELP)
    while True:
        try:
            line = input("teach> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not line:
            continue
        p = line.split()
        c = p[0].lower()
        try:
            if c == "q":
                break
            elif c == "up":
                arm.upright(arm.state()[5])
            elif c == "xyz" and 3 <= len(p) <= 5:
                if not kin.measured and not arm.dry_run:
                    print("Measure the arm first and set geometry.measured = true in config.json")
                    continue
                v = [float(t) for t in p[1:]]
                z = v[2] if len(v) > 2 else 5.0
                arm.move_to(v[0], v[1], z, v[3] if len(v) > 3 else 0.0)
                print("tip should be at x=%.1f y=%.1f z=%.1f cm" % kin.tip(arm.state()[:5]))
            elif c == "j" and len(p) == 3:
                ch = int(p[1])
                arm.move_joint(ch, arm.state()[ch] + float(p[2]))
            elif c == "m" and len(p) == 3:
                arm.move_joint(int(p[1]), float(p[2]))
            elif c == "g" and len(p) == 2:
                arm.open_gripper() if p[1] == "open" else arm.close_gripper()
            elif c == "save" and len(p) == 2:
                arm.save_pose(p[1])
                print("Saved:", p[1], arm.data["poses"][p[1]])
            elif c == "go" and len(p) == 2:
                arm.goto(p[1])
            elif c == "list":
                for k, v in arm.data["poses"].items():
                    print(f"  {k}: {v}")
                print("  gripper_open =", arm.data["gripper_open"],
                      " gripper_close =", arm.data["gripper_close"])
            elif c == "show":
                s = arm.state()
                print([round(a, 1) for a in s], " tip: x=%.1f y=%.1f z=%.1f cm" % kin.tip(s[:5]))
            elif c == "gset" and len(p) == 2 and p[1] in ("open", "close"):
                arm.data["gripper_" + p[1]] = round(arm.state()[5], 1)
                arm.save_poses()
                print("Gripper angle saved:", arm.data["gripper_" + p[1]])
            elif c == "speed" and len(p) == 2:
                arm.set_speed(float(p[1]))
            elif c == "stop":
                arm.stop()
            else:
                print(HELP)
        except (ArmError, ValueError, IndexError) as e:
            print("Error:", e)
    arm.close()


if __name__ == "__main__":
    main()
