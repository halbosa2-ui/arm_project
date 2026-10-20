"""
vault.py: الدماغ الثاني. مجلد ملفات Markdown يفتحه Obsidian مباشرة.

vault/
  classes/      ملف لكل صنف (قالب ثابت)
  decisions/    سجل القرارات (ملف لكل يوم + log.jsonl للتحليل)
  rules/
    active/     قواعد معتمدة (أنت فقط تنقل إليها)
    proposed/   قواعد يقترحها الـ agent وتنتظر موافقتك
  corrections/  تصحيحات المستخدم

صلاحيات الـ agent (تُفرض هنا في الكود، لا في الطلب النصي فقط):
  - يقرأ: classes و rules/active
  - يكتب: rules/proposed فقط
  - الكود (لا الـ agent) هو من يكتب decisions و corrections
"""
import json
import re
import time
from pathlib import Path

CLASS_TEMPLATE = """---
type: class
label: {label}
created: {date}
---
# {label}

## الوصف
{description}

## ما يميزه بصرياً
-

## أخطاء شائعة (يُخلط مع)

## ملاحظات
"""

MAX_TEXT = 4000  # أقصى طول نص يُعاد للـ agent من أي أداة


def _safe(name):
    """اسم ملف آمن: يمنع .. والمسارات."""
    s = re.sub(r"[^\w\-]+", "_", str(name), flags=re.UNICODE).strip("_")
    return s[:60] or "unnamed"


class Vault:
    def __init__(self, root="vault"):
        self.root = Path(root).resolve()
        for sub in ("classes", "decisions", "rules/active", "rules/proposed", "corrections"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    def _path(self, *parts):
        p = self.root.joinpath(*parts).resolve()
        if self.root not in p.parents:
            raise ValueError("مسار خارج الـ vault")
        return p

    # ---------- الأصناف ----------
    def ensure_class(self, label, description=""):
        p = self._path("classes", _safe(label) + ".md")
        if not p.exists():
            p.write_text(CLASS_TEMPLATE.format(
                label=label, date=time.strftime("%Y-%m-%d"),
                description=description or "(لم يُكتب بعد)"), encoding="utf-8")
        return p

    def list_classes(self):
        return sorted(p.stem for p in (self.root / "classes").glob("*.md"))

    def read_class(self, label):
        p = self._path("classes", _safe(label) + ".md")
        if not p.exists():
            return f"لا يوجد ملف للصنف '{label}'."
        return p.read_text(encoding="utf-8")[:MAX_TEXT]

    def add_confusion(self, label, confused_with, note=""):
        """سجّل في ملف الصنف أنه يُخلط مع صنف آخر."""
        p = self.ensure_class(label)
        text = p.read_text(encoding="utf-8")
        line = f"- يُخلط مع [[{_safe(confused_with)}]] ({time.strftime('%Y-%m-%d')}) {note}".rstrip()
        marker = "## أخطاء شائعة (يُخلط مع)\n"
        if marker in text:
            text = text.replace(marker, marker + line + "\n", 1)
        else:
            text += "\n" + line + "\n"
        p.write_text(text, encoding="utf-8")

    # ---------- القواعد ----------
    def read_rules(self):
        parts = []
        for p in sorted((self.root / "rules" / "active").glob("*.md")):
            parts.append(f"### {p.stem}\n{p.read_text(encoding='utf-8')}")
        return ("\n\n".join(parts) or "لا توجد قواعد معتمدة بعد.")[:MAX_TEXT]

    def propose_rule(self, title, text, evidence=""):
        p = self._path("rules", "proposed", f"{time.strftime('%Y%m%d-%H%M%S')}-{_safe(title)}.md")
        p.write_text(f"---\nstatus: proposed\ncreated: {time.strftime('%Y-%m-%d')}\n---\n"
                     f"# {title}\n\n{text}\n\n## الدليل\n{evidence}\n", encoding="utf-8")
        return p.name

    # ---------- السجل والتصحيحات (يكتبها الكود فقط) ----------
    def log_decision(self, rec):
        rec = dict(rec)
        rec.setdefault("time", time.strftime("%Y-%m-%d %H:%M:%S"))
        with open(self._path("decisions", "log.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        day = self._path("decisions", time.strftime("%Y-%m-%d") + ".md")
        line = (f"- {rec['time'][11:]} | رؤية: {rec.get('vision_label')} ({rec.get('vision_conf'):.2f})"
                f" ← النهائي: **{rec.get('final')}** | المصدر: {rec.get('source')}"
                f" | {rec.get('reason', '')}\n")
        with open(day, "a", encoding="utf-8") as f:
            f.write(line)

    def add_correction(self, predicted, correct, note="", image_id=""):
        p = self._path("corrections", f"{time.strftime('%Y%m%d-%H%M%S')}-{_safe(correct)}.md")
        p.write_text(f"---\ntype: correction\ndate: {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
                     f"image: {image_id}\n---\nتوقع النظام: [[{_safe(predicted)}]]\n"
                     f"الصحيح: [[{_safe(correct)}]]\nملاحظة: {note}\n", encoding="utf-8")
        self.ensure_class(correct)
        if predicted != correct:
            self.add_confusion(correct, predicted, note)
            self.add_confusion(predicted, correct, note)
