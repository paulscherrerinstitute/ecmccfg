"""Compare the actual axis renderer against the pinned pre-profile release."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import yaml

BASE = Path(sys.argv[1]).resolve()
HEAD = Path(__file__).resolve().parents[1]

def render(root, source, output):
    jinja = root / "scripts/jinja2"
    return subprocess.run(
        [sys.executable, str(jinja / "axisYamlJinja2.py"),
         "-T", str(jinja / "templates"), "-D", str(source),
         "-d", str(output.parent), "-o", output.name],
        cwd=root, capture_output=True, text=True, timeout=30)

def main():
    import difflib
    checked = 0
    rejected = []
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for source in sorted(BASE.rglob("*.yaml")) + sorted(BASE.rglob("*.yml")):
            if ".git" in source.parts:
                continue
            try:
                document = yaml.safe_load(source.read_text())
            except (ValueError, OSError, yaml.YAMLError):
                continue
            if not isinstance(document, dict) or not isinstance(document.get("axis"), dict):
                continue
            if any(isinstance(document.get(s), dict) and "slave" in document[s]
                   for s in ("drive", "encoder", "input")):
                continue
            a, b = tmp / "baseline.cmd", tmp / "candidate.cmd"
            a.unlink(missing_ok=True)
            b.unlink(missing_ok=True)
            old = render(BASE, source, a)
            new = render(HEAD, source, b)
            label = str(source.relative_to(BASE))
            if old.returncode or not a.exists():
                rejected.append(label)
                if not new.returncode and b.exists():
                    failures.append(label + ": previously rejected input now accepted")
                continue
            checked += 1
            if new.returncode or not b.exists():
                failures.append(label + ": candidate failed: " + new.stderr)
            elif a.read_bytes() != b.read_bytes():
                failures.append(label + ": output differs\n" + "".join(
                    difflib.unified_diff(a.read_text().splitlines(True),
                                         b.read_text().splitlines(True))))
            else:
                print("IDENTICAL", label)
    print(f"Compared {checked} baseline-renderable legacy axis files.")
    print(f"Baseline-rejected files ({len(rejected)}):", *rejected, sep="\n")
    if not checked:
        failures.append("No baseline-renderable fixtures found")
    if failures:
        raise SystemExit("\n".join(failures))

if __name__ == "__main__":
    main()
