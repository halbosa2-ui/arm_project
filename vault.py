"""
vault.py: the second brain. A folder of Markdown files that Obsidian opens directly.

vault/
  classes/      one file per class (fixed template)
  decisions/    decision log (one file per day + log.jsonl for analysis)
  rules/
    active/     approved rules (only you move files here)
    proposed/   rules proposed by the agent, waiting for your approval
  corrections/  user corrections

Agent permissions (enforced here in the code, not only in the text prompt):
  - reads: classes and rules/active
  - writes: rules/proposed only
  - the code (not the agent) writes decisions and corrections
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

## Description
{description}

## Visual features
-

## Common mistakes (confused with)

## Notes
"""

CONFUSION_MARKER = "## Common mistakes (confused with)\n"
OLD_CONFUSION_MARKER = "## أخطاء شائعة (يُخلط مع)\n"  # heading in class files created before the English version

MAX_TEXT = 4000  # maximum text length returned to the agent by any tool


def _safe(name):
    """Safe file name: blocks .. and paths."""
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
            raise ValueError("Path is outside the vault")
        return p

    # ---------- Classes ----------
    def ensure_class(self, label, description=""):
        p = self._path("classes", _safe(label) + ".md")
        if not p.exists():
            p.write_text(CLASS_TEMPLATE.format(
                label=label, date=time.strftime("%Y-%m-%d"),
                description=description or "(not written yet)"), encoding="utf-8")
        return p

    def list_classes(self):
        return sorted(p.stem for p in (self.root / "classes").glob("*.md"))

    def read_class(self, label):
        p = self._path("classes", _safe(label) + ".md")
        if not p.exists():
            return f"No file for class '{label}'."
        return p.read_text(encoding="utf-8")[:MAX_TEXT]

    def add_confusion(self, label, confused_with, note=""):
        """Record in the class file that it gets confused with another class."""
        p = self.ensure_class(label)
        text = p.read_text(encoding="utf-8")
        line = f"- confused with [[{_safe(confused_with)}]] ({time.strftime('%Y-%m-%d')}) {note}".rstrip()
        for marker in (CONFUSION_MARKER, OLD_CONFUSION_MARKER):
            if marker in text:
                text = text.replace(marker, marker + line + "\n", 1)
                break
        else:
            text += "\n" + line + "\n"
        p.write_text(text, encoding="utf-8")

    # ---------- Rules ----------
    def read_rules(self):
        parts = []
        for p in sorted((self.root / "rules" / "active").glob("*.md")):
            parts.append(f"### {p.stem}\n{p.read_text(encoding='utf-8')}")
        return ("\n\n".join(parts) or "No approved rules yet.")[:MAX_TEXT]

    def propose_rule(self, title, text, evidence=""):
        p = self._path("rules", "proposed", f"{time.strftime('%Y%m%d-%H%M%S')}-{_safe(title)}.md")
        p.write_text(f"---\nstatus: proposed\ncreated: {time.strftime('%Y-%m-%d')}\n---\n"
                     f"# {title}\n\n{text}\n\n## Evidence\n{evidence}\n", encoding="utf-8")
        return p.name

    # ---------- Log and corrections (written by the code only) ----------
    def log_decision(self, rec):
        rec = dict(rec)
        rec.setdefault("time", time.strftime("%Y-%m-%d %H:%M:%S"))
        with open(self._path("decisions", "log.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        day = self._path("decisions", time.strftime("%Y-%m-%d") + ".md")
        line = (f"- {rec['time'][11:]} | vision: {rec.get('vision_label')} ({rec.get('vision_conf'):.2f})"
                f" -> final: **{rec.get('final')}** | source: {rec.get('source')}"
                f" | {rec.get('reason', '')}\n")
        with open(day, "a", encoding="utf-8") as f:
            f.write(line)

    def add_correction(self, predicted, correct, note="", image_id=""):
        p = self._path("corrections", f"{time.strftime('%Y%m%d-%H%M%S')}-{_safe(correct)}.md")
        p.write_text(f"---\ntype: correction\ndate: {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
                     f"image: {image_id}\n---\nSystem predicted: [[{_safe(predicted)}]]\n"
                     f"Correct: [[{_safe(correct)}]]\nNote: {note}\n", encoding="utf-8")
        self.ensure_class(correct)
        if predicted != correct:
            self.add_confusion(correct, predicted, note)
            self.add_confusion(predicted, correct, note)
