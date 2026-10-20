"""
vision.py: الرؤية من كاميرا اللابتوب المدمجة (فرع الاختبار laptop-camera-test).

تلتقط صورة بـ cv2.VideoCapture وتصنفها بنموذج MobileNetV2 جاهز (1000 صنف من ImageNet:
كوب، هاتف، قارورة...). هذا للاختبار فقط حتى يُدرَّب نموذج أصناف المشروع.
الناتج بنفس شكل manual_vision في main.py:
    {"top": [(label, conf), ...], "image_id": "20261021_004512.jpg"}

إن فتحت كاميرا خاطئة أو لم تفتح: غيّر رقم الكاميرا بـ --camera 1 (أو 2).
على فرع main ستكون الكاميرا USB فوق السير، وغالباً رقمها 1 لأن المدمجة تأخذ 0.

أمثلة:
  python vision.py                 # نافذة حية: مسافة للتصنيف، q للخروج
  python vision.py --once          # صورة واحدة، تطبع النتيجة وتخرج
  python vision.py --camera 1      # كاميرا أخرى
"""
import argparse
import os
import sys
import time
import urllib.request

import cv2
import numpy as np
import onnxruntime as ort

MODEL_DIR = "models"
MODEL_URL = "https://github.com/onnx/models/raw/main/validated/vision/classification/mobilenet/model/mobilenetv2-12.onnx"
LABELS_URL = "https://raw.githubusercontent.com/onnx/models/main/validated/vision/classification/synset.txt"
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def _download(url, path):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        print(f"تنزيل {os.path.basename(path)} (مرة واحدة فقط)...")
        urllib.request.urlretrieve(url, path)
    return path


def _load_labels(path):
    # كل سطر: "n03063599 coffee mug" -> نأخذ الاسم الأول فقط
    with open(path, encoding="utf-8") as f:
        return [line.split(" ", 1)[1].split(",")[0].strip() for line in f if line.strip()]


class Vision:
    def __init__(self, camera=0, top_k=3, save_dir="captures"):
        # CAP_DSHOW على ويندوز يفتح الكاميرا أسرع ويتجنب تحذيرات MSMF
        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        self.cap = cv2.VideoCapture(camera, backend)
        if not self.cap.isOpened():
            raise SystemExit(f"تعذر فتح الكاميرا رقم {camera}. جرّب --camera 1 أو 2، "
                             "وتأكد أن تطبيقاً آخر لا يستخدمها وأن إذن الكاميرا مفعّل في ويندوز.")
        self.top_k = top_k
        self.save_dir = save_dir
        os.makedirs(save_dir, exist_ok=True)
        model = _download(MODEL_URL, os.path.join(MODEL_DIR, "mobilenetv2-12.onnx"))
        self.labels = _load_labels(_download(LABELS_URL, os.path.join(MODEL_DIR, "synset.txt")))
        self.session = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        # أول الإطارات تكون مظلمة ريثما تضبط الكاميرا السطوع
        for _ in range(10):
            self.cap.read()

    def read(self):
        ok, frame = self.cap.read()
        if not ok:
            raise RuntimeError("الكاميرا لم تُرجع صورة")
        return frame

    def _prepare(self, frame):
        # قص مربع من الوسط ثم 224x224 بتطبيع ImageNet
        h, w = frame.shape[:2]
        s = min(h, w)
        y, x = (h - s) // 2, (w - s) // 2
        img = cv2.resize(frame[y:y + s, x:x + s], (224, 224))
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        img = (img - MEAN) / STD
        return img.transpose(2, 0, 1)[None]

    def predict(self, frame):
        logits = self.session.run(None, {self.input_name: self._prepare(frame)})[0][0]
        p = np.exp(logits - logits.max())
        p /= p.sum()
        idx = np.argsort(-p)[:self.top_k]
        return [(self.labels[i], float(p[i])) for i in idx]

    def classify(self, frame=None):
        """يلتقط صورة (إن لم تُعطَ) ويصنفها ويحفظها. يرجع قاموس الرؤية لـ main.process."""
        if frame is None:
            frame = self.read()
        image_id = time.strftime("%Y%m%d_%H%M%S") + ".jpg"
        cv2.imwrite(os.path.join(self.save_dir, image_id), frame)
        return {"top": self.predict(frame), "image_id": image_id}

    def close(self):
        self.cap.release()
        cv2.destroyAllWindows()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", type=int, default=0, help="رقم الكاميرا: 0 المدمجة عادةً")
    ap.add_argument("--once", action="store_true", help="صورة واحدة بدون نافذة")
    args = ap.parse_args()

    vision = Vision(args.camera)
    try:
        if args.once:
            r = vision.classify()
            print(r["image_id"], " | ".join(f"{l} {c:.2f}" for l, c in r["top"]))
            return
        print("امسك الجسم أمام الكاميرا. مسافة = تصنيف وحفظ الصورة، q = خروج.")
        while True:
            frame = vision.read()
            label, conf = vision.predict(frame)[0]
            view = frame.copy()
            cv2.putText(view, f"{label} {conf:.2f}", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)
            cv2.imshow("vision (laptop camera)", view)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord(" "):
                r = vision.classify(frame)
                print(r["image_id"], " | ".join(f"{l} {c:.2f}" for l, c in r["top"]))
    finally:
        vision.close()


if __name__ == "__main__":
    main()
