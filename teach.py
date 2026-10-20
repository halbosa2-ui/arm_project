"""
teach.py: أداة تعليم الأوضاع. حرّك الذراع بالأوامر ثم احفظ كل وضع باسمه.

تشغيل على العتاد:   python teach.py --port COM3        (ويندوز)
                    python teach.py --port /dev/ttyACM0 (لينكس)
تجربة بدون عتاد:    python teach.py --dry-run

الأوضاع المطلوبة (بهذه الأسماء): home, above_pick, pick, bin_A, bin_B, bin_C, bin_D
نصيحة: ابدأ بسرعة بطيئة (speed 0.5) وحرّك بخطوات صغيرة (5 درجات).
"""
import argparse

from arm import Arm, ArmError, JOINTS

HELP = """
الأوامر:
  j <مفصل 0-5> <+/-درجات>   حرّك مفصلاً نسبياً      مثال:  j 1 +5
  m <مفصل 0-5> <زاوية>      حرّك مفصلاً إلى زاوية    مثال:  m 0 90
  g open | g close          افتح / أغلق المقبض
  save <اسم>                احفظ الوضع الحالي        مثال:  save pick
  go <اسم>                  اذهب إلى وضع محفوظ
  list                      اعرض الأوضاع المحفوظة
  show                      اعرض الزوايا الحالية
  gset open|close           احفظ زاوية المقبض الحالية كزاوية فتح/إغلاق
  speed <0.2-5>             غيّر السرعة
  stop                      أوقف الحركة
  q                         خروج
المفاصل: """ + ", ".join(f"{i}={n}" for i, n in enumerate(JOINTS))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--poses", default="poses.json")
    args = ap.parse_args()

    arm = Arm(port=args.port, dry_run=args.dry_run, poses_path=args.poses)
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
            elif c == "j" and len(p) == 3:
                ch = int(p[1])
                arm.move_joint(ch, arm.state()[ch] + float(p[2]))
            elif c == "m" and len(p) == 3:
                arm.move_joint(int(p[1]), float(p[2]))
            elif c == "g" and len(p) == 2:
                arm.open_gripper() if p[1] == "open" else arm.close_gripper()
            elif c == "save" and len(p) == 2:
                arm.save_pose(p[1])
                print("تم الحفظ:", p[1], arm.data["poses"][p[1]])
            elif c == "go" and len(p) == 2:
                arm.goto(p[1])
            elif c == "list":
                for k, v in arm.data["poses"].items():
                    print(f"  {k}: {v}")
                print("  gripper_open =", arm.data["gripper_open"],
                      " gripper_close =", arm.data["gripper_close"])
            elif c == "show":
                print([round(a, 1) for a in arm.state()])
            elif c == "gset" and len(p) == 2 and p[1] in ("open", "close"):
                arm.data["gripper_" + p[1]] = round(arm.state()[5], 1)
                arm.save_poses()
                print("تم حفظ زاوية المقبض:", arm.data["gripper_" + p[1]])
            elif c == "speed" and len(p) == 2:
                arm.set_speed(float(p[1]))
            elif c == "stop":
                arm.stop()
            else:
                print(HELP)
        except (ArmError, ValueError, IndexError) as e:
            print("خطأ:", e)
    arm.close()


if __name__ == "__main__":
    main()
