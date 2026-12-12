"""
main.py: connects the vision, the agent and the arm.

Fast path:  confidence >= threshold  -> straight to the arm (no agent)
Slow path:  confidence <  threshold  -> the agent decides, and if it is not confident it asks the human
After every decision: it is logged in the vault. A human correction is logged as a correction.

Where to pick:
  --vision camera  the camera finds the item (locate.py), the arm computes its angles (kinematics.py)
                   and picks it where it lies. This is the real mode.
  --vision manual  you type the class (and optionally the position "@ x y"); for tests without a camera.
  --demo           fixed examples, picked at camera_pick.pick_default.

Examples:
  python main.py --dry-run --demo                      # full run with no hardware and no internet
  python main.py --dry-run --vision camera             # real camera, simulated arm
  python main.py --port COM3 --vision camera           # everything real
  python main.py --port COM3 --vision camera --agent claude
"""
import argparse
import json
import math
import time

from agent import Agent, OfflineAgent
from arm import Arm, ArmError
from kinematics import Kinematics
from vault import Vault

# Demo data: (candidates, true class) to try both paths
DEMO = [
    ([("A", 0.96), ("B", 0.03)], "A"),
    ([("B", 0.55), ("C", 0.40)], "C"),
    ([("D", 0.91), ("A", 0.05)], "D"),
    ([("C", 0.35), ("A", 0.33)], "A"),
]


def manual_vision(cfg):
    s = input("Vision result (example: A 0.62 B 0.30 @ 18 -3 45) or q to quit: ").split()
    if not s or s[0] == "q":
        return None
    where = list(cfg["camera_pick"]["pick_default"]) + [0.0]
    if "@" in s:
        i = s.index("@")
        nums = [float(v) for v in s[i + 1:]]
        where = (nums + [0.0])[:3] if len(nums) >= 2 else where
        s = s[:i]
    pairs = [(s[i], float(s[i + 1])) for i in range(0, len(s) - 1, 2)]
    return {"top": sorted(pairs, key=lambda x: -x[1]), "image_id": ""}, None, tuple(where)


def ask_human(vision, suggested, truth=None):
    if truth is not None:  # demo mode
        print(f"   [user answers automatically] correct class = {truth}")
        return truth
    ans = input(f"   The agent suggests '{suggested}'. Type the correct class (Enter to accept): ").strip()
    return ans or suggested


def process(vision, truth, cfg, vault, agent, arm, where):
    """where = (x, y, grasp_angle): the item's position in cm, from the camera."""
    top_label, top_conf = vision["top"][0]
    reason, source, final = "", "vision", top_label

    if top_conf < cfg["threshold"]:
        d = agent.decide(vision)
        final, reason, source = d.label, d.reason, d.source
        print(f"   agent: {d.label} (confidence {d.confidence:.2f}) ask user={d.ask_user} | {d.reason}")
        if d.ask_user:
            human = ask_human(vision, d.label, truth)
            if human != d.label:
                vault.add_correction(d.label, human, "Corrected by the user after the agent's suggestion", vision.get("image_id", ""))
            final, source = human, "user"

    if final not in cfg["bins"]:
        vault.ensure_class(final)
        print(f"   new class '{final}' -> bin {cfg['unknown_bin']}")
        bin_name = cfg["unknown_bin"]
    else:
        bin_name = cfg["bins"][final]

    cp = cfg["camera_pick"]
    x, y, angle = where
    try:
        arm.pick_at(x, y, angle, cp["bin_xy"][bin_name], cp["pick_z"], cp["hover_z"], cp["drop_z"])
    except ArmError as e:
        print(f"   NOT picked: {e}")
        return False
    vault.log_decision({"vision_label": top_label, "vision_conf": top_conf, "final": final,
                        "source": source, "reason": reason, "truth": truth,
                        "image_id": vision.get("image_id", ""), "x": round(x, 1), "y": round(y, 1)})
    print(f"   done: {final} picked at x={x:.1f} y={y:.1f} cm -> {bin_name} (source: {source})")
    return True


def camera_loop(vision, cfg, vault, agent, arm):
    """Watches the belt. When an item has stayed still for stable_seconds, it is classified and picked."""
    import cv2
    from locate import Locator
    cp = cfg["camera_pick"]
    loc = Locator(min_area_px=cp["min_area_px"], diff_threshold=cp["diff_threshold"])
    print("Watching the belt. Keys in the camera window: b = new background (belt empty), q = quit.")
    still_since, last, handled_at = None, None, None
    while True:
        frame = vision.read()
        det = loc.find(frame) if loc.background is not None else None
        msg = ""
        if det is None:
            still_since, last, handled_at = None, None, None
        else:
            moved = last is None or math.hypot(det.x - last[0], det.y - last[1]) > 0.5
            last = (det.x, det.y)
            if moved:
                still_since = time.time()
            if handled_at and math.hypot(det.x - handled_at[0], det.y - handled_at[1]) < 1.5:
                msg = "Already tried here: move or remove the item"
            elif det.clipped:
                msg = "Item is partly outside the marks"
            elif det.width > cp["max_grip_width"]:
                msg = f"Too wide for the gripper ({det.width:.1f} cm)"
            elif not arm.kin.reachable(det.x, det.y, cp["pick_z"], det.grasp_angle):
                msg = "The arm cannot reach it here"
            elif time.time() - still_since >= cp["stable_seconds"]:
                cv2.imshow("belt", loc.draw(frame, det, "Picking..."))
                cv2.waitKey(1)
                r = vision.classify(det.crop)
                print(f"\nitem at x={det.x:.1f} y={det.y:.1f} cm, angle {det.grasp_angle:.0f}, "
                      f"width {det.width:.1f} cm | vision: {r['top']}")
                process(r, None, cfg, vault, agent, arm, (det.x, det.y, det.grasp_angle))
                handled_at = (det.x, det.y)
                for _ in range(5):   # drop the images taken while the arm was moving
                    vision.read()
                continue
            else:
                msg = "Item still: waiting..."
        cv2.imshow("belt", loc.draw(frame, det, msg))
        key = cv2.waitKey(30) & 0xFF
        if key == ord("q"):
            break
        if key == ord("b"):
            loc.set_background(frame)
            print("New background saved")


def build_parser():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--port")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--agent", choices=["claude", "offline"], default="offline")
    ap.add_argument("--vision", choices=["manual", "camera", "laptop"], default="manual",
                    help="camera (or laptop, the same) = find and classify the item with the camera")
    ap.add_argument("--camera", type=int, help="camera number (default: camera_pick.camera in config.json)")
    return ap


def main(args=None, arm=None):
    """arm: a ready arm (run.py passes it after zeroing) instead of opening the port a second time."""
    args = args or build_parser().parse_args()

    with open(args.config, encoding="utf-8") as f:
        cfg = json.load(f)

    kin = Kinematics(cfg["geometry"])
    dry = args.dry_run or (args.port is None and arm is None)
    if not kin.measured and not dry:
        raise SystemExit("The arm lengths in config.json are placeholders. Measure the arm, write the lengths "
                         "in \"geometry\" and set \"measured\": true (see camera_pick_guide.html).")

    vault = Vault(cfg["vault"])
    for label, desc in cfg["classes"].items():
        vault.ensure_class(label, desc)

    arm = arm or Arm(port=args.port, dry_run=dry, poses_path=cfg["poses"])
    arm.kin = kin
    agent = Agent(vault, list(cfg["classes"])) if args.agent == "claude" else OfflineAgent()

    vision = None
    if args.vision in ("camera", "laptop") and not args.demo:
        from vision import Vision  # needs opencv and onnxruntime only in this mode
        vision = Vision(cfg["camera_pick"]["camera"] if args.camera is None else args.camera)

    try:
        arm.upright()
        if args.demo:
            x, y = cfg["camera_pick"]["pick_default"]
            for i, (top, truth) in enumerate(DEMO, 1):
                print(f"\n#{i} vision: {top}")
                process({"top": top, "image_id": f"demo{i}"}, truth, cfg, vault, agent, arm, (x, y, 0.0))
        elif vision:
            camera_loop(vision, cfg, vault, agent, arm)
        else:
            while True:
                r = manual_vision(cfg)
                if r is None:
                    break
                process(r[0], r[1], cfg, vault, agent, arm, r[2])
    finally:
        arm.close()
        if vision:
            vision.close()


if __name__ == "__main__":
    main()
