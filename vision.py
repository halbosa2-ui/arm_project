"""
vision.py: vision from the laptop's built-in camera (test branch laptop-camera-test).

Captures an image with cv2.VideoCapture and classifies it with a pretrained MobileNetV2 model
(1000 ImageNet classes: cup, phone, bottle...). This is for testing only, until a model is
trained on the project's own classes.
The output has the same shape as manual_vision in main.py:
    {"top": [(label, conf), ...], "image_id": "20261021_004512.jpg"}

If the wrong camera opens, or none opens: change the camera number with --camera 1 (or 2).
On the main branch the camera will be a USB camera above the belt, usually number 1,
because the built-in camera takes 0.

Examples:
  python vision.py                 # live window: space to classify, q to quit
  python vision.py --once          # one image, prints the result and exits
  python vision.py --camera 1      # another camera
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
        print(f"Downloading {os.path.basename(path)} (only once)...")
        urllib.request.urlretrieve(url, path)
    return path


def _load_labels(path):
    # Each line: "n03063599 coffee mug" -> keep only the first name
    with open(path, encoding="utf-8") as f:
        return [line.split(" ", 1)[1].split(",")[0].strip() for line in f if line.strip()]


class Vision:
    def __init__(self, camera=0, top_k=3, save_dir="captures"):
        # CAP_DSHOW on Windows opens the camera faster and avoids MSMF warnings
        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        self.cap = cv2.VideoCapture(camera, backend)
        if not self.cap.isOpened():
            raise SystemExit(f"Could not open camera {camera}. Try --camera 1 or 2, "
                             "and make sure no other app is using it and camera access is allowed in Windows.")
        self.top_k = top_k
        self.save_dir = save_dir
        os.makedirs(save_dir, exist_ok=True)
        model = _download(MODEL_URL, os.path.join(MODEL_DIR, "mobilenetv2-12.onnx"))
        self.labels = _load_labels(_download(LABELS_URL, os.path.join(MODEL_DIR, "synset.txt")))
        self.session = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        # The first frames are dark while the camera adjusts its brightness
        for _ in range(10):
            self.cap.read()

    def read(self):
        ok, frame = self.cap.read()
        if not ok:
            raise RuntimeError("The camera did not return an image")
        return frame

    def _prepare(self, frame):
        # Crop a square from the centre, then 224x224 with ImageNet normalisation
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
        """Captures an image (if none is given), classifies it and saves it. Returns the vision dict for main.process."""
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
    ap.add_argument("--camera", type=int, default=0, help="camera number: 0 is usually the built-in one")
    ap.add_argument("--once", action="store_true", help="one image, no window")
    args = ap.parse_args()

    vision = Vision(args.camera)
    try:
        if args.once:
            r = vision.classify()
            print(r["image_id"], " | ".join(f"{l} {c:.2f}" for l, c in r["top"]))
            return
        print("Hold the object in front of the camera. Space = classify and save the image, q = quit.")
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
