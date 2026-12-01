"""Validate a fresh copy with site-packages disabled; no installation or network."""
import compileall
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree

from run_all import ROOT, privacy_check, public_files


def check_links():
    errors = []
    for file in public_files():
        if file.suffix != ".md":
            continue
        for link in re.findall(r"\]\(([^\s)]+)\)", file.read_text(encoding="utf-8")):
            if "://" in link or link.startswith("#"):
                continue
            if not (file.parent / link.split("#")[0]).exists():
                errors.append(file.relative_to(ROOT).as_posix() + ":" + link)
    return errors


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="portfolio-clean-") as tmp:
        copied = Path(tmp) / "portfolio"
        for file in public_files():
            target = copied / file.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, target)
        result = subprocess.run([sys.executable, "-S", "-X", "utf8", "run_all.py"],
                                cwd=copied, text=True, encoding="utf-8", capture_output=True)
        if result.returncode:
            print("CLEAN_ROOM=FAIL")
            print(result.stdout.replace(str(copied), "."))
            print(result.stderr.replace(str(copied), "."))
            return 1
        validation = json.loads((copied / "examples/validation.json").read_text(encoding="utf-8"))
        assert validation["tests_run"] >= 24 and validation["errors"] == validation["failures"] == 0
    links = []
    svgs = [f for f in public_files() if f.suffix == ".svg"]
    for file in svgs:
        ElementTree.parse(file)
    compiled = compileall.compile_dir(str(ROOT), quiet=1)
    scan = privacy_check()
    report = {
        "fresh_directory_run": True, "third_party_site_packages_disabled": True,
        "clean_room_exit": 0, "tests_run": validation["tests_run"],
        "failures": validation["failures"], "errors": validation["errors"],
        "svg_xml_valid": len(svgs), "broken_local_links": links,
        "all_python_compiled": compiled, "public_scan": scan,
        "scope": "fresh directory on same OS/Python, not a cross-platform OS validation",
    }
    (ROOT / "examples/clean_room.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    links = check_links()
    report["broken_local_links"] = links
    (ROOT / "examples/clean_room.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if compiled and scan["passed"] and not links else 1


if __name__ == "__main__":
    raise SystemExit(main())
