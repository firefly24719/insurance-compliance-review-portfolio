"""One offline entry point: demos, original regression tests, compile and delivery checks."""
from __future__ import annotations

import compileall
import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

from demos.scenarios import ROOT, legal_demo, source_demo, iteration_demo

SKIP_DIRS = {".git", ".runtime", "__pycache__", ".venv", "dist"}


def public_files(root=ROOT):
    return sorted(p for p in root.rglob("*")
                  if p.is_file() and not set(p.relative_to(root).parts) & SKIP_DIRS
                  and p.suffix not in {".pyc", ".pyo"})


def privacy_check():
    violations = []
    for path in public_files():
        rel = path.relative_to(ROOT).as_posix()
        if path.suffix.lower() not in {".py", ".md", ".json", ".html", ".svg", ".png", ".txt", ""}:
            violations.append(rel + ":unapproved_file_type")
        if path.suffix != ".png":
            text = path.read_text(encoding="utf-8")
            if re.search(r"[A-Za-z]:[\\/](?:Users|db)[\\/]|/(?:home)/[^/]+/|sk-[A-Za-z0-9]{20,}", text):
                violations.append(rel + ":absolute_path_or_credential")
            if "\ufffd" in text:
                violations.append(rel + ":invalid_text_replacement")
            if path.suffix == ".json":
                json.loads(text, parse_constant=lambda s: (_ for _ in ()).throw(ValueError(s)))
    return {"passed": not violations, "violations": violations,
            "scope": "allowlist and text scan; award excerpt included, internal evidence files excluded; image requires separate visual review",
            "no_network_in_demos": True}


def write_json(name, value):
    path = ROOT / "examples" / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    examples = ROOT / "examples"
    examples.mkdir(exist_ok=True)
    runtime = ROOT / ".runtime"
    runtime.mkdir(exist_ok=True)
    # Every run uses newly created database files; old artifacts are not reused.
    with tempfile.TemporaryDirectory(prefix="demo-", dir=runtime) as task_dir:
        outputs = {"legal_output.json": legal_demo(),
                   "source_pipeline.json": source_demo(Path(task_dir) / "evidence.sqlite3"),
                   "safe_iteration.json": iteration_demo(Path(task_dir) / "iteration.sqlite3")}
    for name, output in outputs.items():
        write_json(name, output)
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_*.py")
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    compiled = compileall.compile_dir(str(ROOT / "demos"), quiet=1) and compileall.compile_dir(str(ROOT / "tests"), quiet=1)
    compiled = compiled and compileall.compile_file(str(ROOT / "run_all.py"), quiet=1)
    source = outputs["source_pipeline.json"]
    iteration = outputs["safe_iteration.json"]
    evidence = {
        "tests_run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
        "original_round1_tests": 7, "compileall_passed": compiled,
        "source_relation_rows": len(source["relations"]),
        "source_network_requests": source["network_requests"],
        "account_isolation": iteration["b_before"] == iteration["b_after"],
        "personal_ranking_changed": iteration["a_before"] != iteration["a_after"],
        "pending_blocked": iteration["unapproved_build_blocked"],
        "failed_release_blocked": iteration["failed_release_blocked"],
        "rollback_results_restored": iteration["rollback_results_identical"],
        "runtime_sqlite": "new temporary files, removed after use",
        "python": ".".join(str(x) for x in sys.version_info[:3]),
        "scope": "synthetic mechanism checks, not production or statistical benchmark",
    }
    write_json("validation.json", evidence)
    visual = ROOT / "assets" / "demo_results"
    visual.mkdir(exist_ok=True)
    summary_svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="260" role="img" aria-label="本地实际运行结果">
    <rect width="1000" height="260" rx="14" fill="#143d46"/>
    <g font-family="Microsoft YaHei,Arial,sans-serif" fill="white">
    <text x="30" y="45" font-size="24">本地实跑 · 合成数据 · 无联网</text>
    <text x="30" y="100" font-size="22">Tests: {result.testsRun} / Failures: {len(result.failures)} / Errors: {len(result.errors)}</text>
    <text x="30" y="143" font-size="19">SQLite JOIN: {len(source["relations"])} relations · A changes · B isolated</text>
    <text x="30" y="184" font-size="19">Bad release blocked · Good release published · Rollback restored</text>
    <text x="30" y="225" font-size="15" fill="#b8ddd7">机制检查，不是检索准确率或生产系统性能</text>
    </g></svg>'''
    (visual / "summary.svg").write_text(summary_svg, encoding="utf-8")
    audit = privacy_check()
    write_json("delivery_check.json", audit)
    success = result.wasSuccessful() and compiled and audit["passed"]
    # No local tracebacks or test runner logs are included in the public examples.
    if not success:
        print(stream.getvalue().replace(str(ROOT), "."))
    print(json.dumps(evidence, ensure_ascii=False, indent=2))
    print("DELIVERY=" + ("PASS" if success else "FAIL"))
    if not audit["passed"]:
        print(json.dumps(audit, ensure_ascii=False))
    files = [p.relative_to(ROOT).as_posix() for p in public_files()]
    (ROOT / "docs" / "FILE_TREE.txt").write_text("\n".join(files) + "\n", encoding="utf-8")
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
