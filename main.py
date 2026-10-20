"""
main.py: ربط الرؤية والـ agent والذراع.

المسار السريع:  ثقة >= threshold  -> الذراع مباشرة (بدون agent)
المسار البطيء:  ثقة <  threshold  -> الـ agent يقرر، وإن لم يكن واثقاً يسأل الإنسان
بعد كل قرار: يُسجَّل في الـ vault. وتصحيح الإنسان يُسجَّل كتصحيح.

الرؤية هنا مؤقتة (يدوية أو تجريبية) حتى تكتمل مرحلة الكاميرا.

أمثلة:
  python main.py --dry-run --demo --agent offline      # تجربة كاملة بدون عتاد وبدون إنترنت
  python main.py --dry-run --demo --agent claude       # مع الـ agent الحقيقي (يحتاج مفتاح API)
  python main.py --port COM3 --agent claude            # على العتاد، وأنت تدخل نتائج الرؤية يدوياً
  python main.py --dry-run --vision laptop             # فرع الاختبار: كاميرا اللابتوب بدل الإدخال اليدوي
"""
import argparse
import json

from agent import Agent, OfflineAgent
from arm import Arm
from vault import Vault

# بيانات تجريبية: (الترشيحات، الصنف الحقيقي) لتجربة المسارين
DEMO = [
    ([("A", 0.96), ("B", 0.03)], "A"),
    ([("B", 0.55), ("C", 0.40)], "C"),
    ([("D", 0.91), ("A", 0.05)], "D"),
    ([("C", 0.35), ("A", 0.33)], "A"),
]


def manual_vision():
    s = input("نتيجة الرؤية (مثال: A 0.62 B 0.30) أو q للخروج: ").split()
    if not s or s[0] == "q":
        return None
    pairs = [(s[i], float(s[i + 1])) for i in range(0, len(s) - 1, 2)]
    return {"top": sorted(pairs, key=lambda x: -x[1]), "image_id": ""}, None


def camera_vision(vision):
    s = input("امسك الجسم أمام الكاميرا ثم Enter (أو q للخروج): ").strip()
    if s == "q":
        return None
    r = vision.classify()
    print(f"   رؤية: {r['top']}  صورة: {r['image_id']}")
    return r, None


def ask_human(vision, suggested, truth=None):
    if truth is not None:  # وضع demo
        print(f"   [المستخدم يجيب تلقائياً] الصنف الصحيح = {truth}")
        return truth
    ans = input(f"   الـ agent يقترح '{suggested}'. اكتب الصنف الصحيح (Enter للموافقة): ").strip()
    return ans or suggested


def process(vision, truth, cfg, vault, agent, arm):
    top_label, top_conf = vision["top"][0]
    reason, source, final = "", "vision", top_label

    if top_conf < cfg["threshold"]:
        d = agent.decide(vision)
        final, reason, source = d.label, d.reason, d.source
        print(f"   agent: {d.label} (ثقة {d.confidence:.2f}) سؤال المستخدم={d.ask_user} | {d.reason}")
        if d.ask_user:
            human = ask_human(vision, d.label, truth)
            if human != d.label:
                vault.add_correction(d.label, human, "صححه المستخدم بعد اقتراح الـ agent", vision.get("image_id", ""))
            final, source = human, "user"

    if final not in cfg["bins"]:
        vault.ensure_class(final)
        print(f"   صنف جديد '{final}' -> صندوق {cfg['unknown_bin']}")
        bin_pose = cfg["unknown_bin"]
    else:
        bin_pose = cfg["bins"][final]

    arm.pick_and_place(bin_pose)
    vault.log_decision({"vision_label": top_label, "vision_conf": top_conf, "final": final,
                        "source": source, "reason": reason, "truth": truth,
                        "image_id": vision.get("image_id", "")})
    print(f"   تم: {final} -> {bin_pose} (المصدر: {source})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--port")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--agent", choices=["claude", "offline"], default="offline")
    ap.add_argument("--vision", choices=["manual", "laptop"], default="manual")
    ap.add_argument("--camera", type=int, default=0, help="رقم الكاميرا مع --vision laptop")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        cfg = json.load(f)

    vault = Vault(cfg["vault"])
    for label, desc in cfg["classes"].items():
        vault.ensure_class(label, desc)

    arm = Arm(port=args.port, dry_run=args.dry_run or args.port is None, poses_path=cfg["poses"])
    missing = arm.missing_poses(list(cfg["bins"].values()) + [cfg["unknown_bin"]])
    if missing:
        raise SystemExit(f"أوضاع غير محفوظة: {missing}. شغّل teach.py أولاً.")

    agent = Agent(vault, list(cfg["classes"])) if args.agent == "claude" else OfflineAgent()

    vision = None
    if args.vision == "laptop":
        from vision import Vision  # يحتاج opencv و onnxruntime فقط في هذا الوضع
        vision = Vision(args.camera)

    try:
        if args.demo:
            for i, (top, truth) in enumerate(DEMO, 1):
                print(f"\n#{i} رؤية: {top}")
                process({"top": top, "image_id": f"demo{i}"}, truth, cfg, vault, agent, arm)
        else:
            while True:
                r = camera_vision(vision) if vision else manual_vision()
                if r is None:
                    break
                process(r[0], r[1], cfg, vault, agent, arm)
    finally:
        arm.close()
        if vision:
            vision.close()


if __name__ == "__main__":
    main()
