#!/usr/bin/env python3
"""Repeatable compilation experiments; standard library only."""
import argparse
import csv
import hashlib
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src/main/java/lab/generated"
FULL = ROOT / "out/full"
MANUAL = ROOT / "out/manual"
GRADLE_OUT = ROOT / "build/classes/java/main"
RESULTS = ROOT / "results"


def sources():
    return sorted(SRC.glob("Component*.java"))


def require_sources():
    files = sources()
    if not files:
        raise SystemExit("No generated sources. Run: python3 scripts/lab.py generate")
    return files


def execute(command, cwd=ROOT, log=None, expected_failure=False):
    start = time.perf_counter()
    result = subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    elapsed = time.perf_counter() - start
    if log is not None:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(result.stdout, encoding="utf-8")
    if (result.returncode != 0) != expected_failure:
        print(result.stdout)
        raise SystemExit(f"Unexpected exit status {result.returncode}: {command}")
    return elapsed, result.stdout


def clear_outputs():
    for path in (FULL, MANUAL, ROOT / "build"):
        if path.exists():
            shutil.rmtree(path)


def generate(count):
    if not 1 <= count <= 10000:
        raise SystemExit("Class count must be between 1 and 10000.")
    if SRC.exists():
        shutil.rmtree(SRC)
    clear_outputs()
    SRC.mkdir(parents=True, exist_ok=True)
    for i in range(count):
        (SRC / f"Component{i:05}.java").write_text(
            "package lab.generated;\n\n"
            f"public class Component{i:05} {{\n"
            "    public int calculate(int value) {\n"
            f"        return value + {i};\n"
            "    }\n}\n", encoding="utf-8")
    print(f"Generated {count} independent Java classes (fresh outputs).")


def modify(count):
    files = require_sources()
    if not 0 <= count <= len(files):
        raise SystemExit(f"Change count must be between 0 and {len(files)}.")
    for file in files[:count]:
        old = file.read_text(encoding="utf-8")
        new, n = re.subn(r"return value \+ (\d+);",
                         lambda m: f"return value + {int(m[1]) + 1};", old)
        if n != 1:
            raise SystemExit(f"Unexpected generated code: {file.name}")
        file.write_text(new, encoding="utf-8")
    print(f"Modified {count} method bodies (no signature changes).")


def snapshot(directory):
    if not directory.exists():
        return {}
    return {str(p.relative_to(directory)): (p.stat().st_mtime_ns,
            hashlib.sha256(p.read_bytes()).hexdigest())
            for p in directory.rglob("*.class")}


def compile_mode(mode, count=None, log=None):
    files = require_sources()
    output = {"full": FULL, "manual": MANUAL, "gradle": GRADLE_OUT}[mode]
    before = snapshot(output)
    if mode == "gradle":
        command = ["gradle", "--offline", "--console=plain", "--info", "compileJava"]
    else:
        if mode == "manual":
            if count is None:  # initialize every class
                chosen = files
            else:
                if not 0 <= count <= len(files):
                    raise SystemExit("Invalid manual class count.")
                if len(before) != len(files):
                    raise SystemExit("Run manual-init before manual compilation.")
                chosen = files[:count]
        else:
            chosen = files
        if not chosen:
            return None, 0, "Skipped by developer; not an automated check."
        output.mkdir(parents=True, exist_ok=True)
        # Argument file avoids OS command-line limits. Its creation is outside timing.
        argfile = ROOT / "out" / f"{mode}.args"
        argfile.write_text("\n".join('"' + str(p) + '"' for p in chosen) + "\n",
                           encoding="utf-8")
        command = ["javac", "-cp", str(output), "-d", str(output),
                   "@" + str(argfile)]
    seconds, details = execute(command, log=log)
    after = snapshot(output)
    rewritten = sum(before.get(p) != sig for p, sig in after.items())
    # Counts output files created/changed, not compiler internals.
    print(f"{mode:>6}: {seconds:.3f} s | class files created/rewritten: {rewritten}")
    if mode == "gradle":
        for line in details.splitlines():
            if "UP-TO-DATE" in line or "Incremental compilation" in line:
                print("  " + line)
    return seconds, rewritten, details


def benchmark(count, changes, repeats):
    if repeats < 1 or not changes or any(x < 0 or x > count for x in changes):
        raise SystemExit("Use positive repeats and change counts between 0 and class count.")
    generate(count)
    RESULTS.mkdir(exist_ok=True)
    logs = Path(tempfile.mkdtemp(prefix="run-", dir=RESULTS))
    print("Warming Gradle (not timed in results)...")
    execute(["gradle", "--offline", "--console=plain", "help"], log=logs / "warmup.log")
    rows = []

    def record(label, trial, mode, manual_count=None):
        print(f"[{label}, trial {trial}] ", end="")
        seconds, changed, _ = compile_mode(mode, manual_count,
            logs / f"{label}-{trial}-{mode}.log")
        rows.append([count, label, trial, mode,
                     "" if seconds is None else f"{seconds:.6f}", changed])
        if seconds is None:
            print("manual: no command (developer knows there is no change)")

    for mode in ("full", "manual", "gradle"):
        record("initial", 1, mode)
    for n in changes:
        for trial in range(1, repeats + 1):
            # Rotate order to reduce systematic ordering bias.
            modify(n)
            modes = ["full", "manual", "gradle"]
            k = (trial - 1) % 3
            for mode in modes[k:] + modes[:k]:
                record(f"change-{n}", trial, mode, n if mode == "manual" else None)

    csv_path = logs / "benchmark.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["source_classes", "scenario", "trial", "mode",
                         "wall_seconds", "class_files_created_or_rewritten"])
        writer.writerows(rows)
    shutil.copyfile(csv_path, RESULTS / "benchmark.csv")
    print("\nMedian wall-clock seconds (blank = manual skip):")
    print(f"{'Scenario':<16}{'Full':>12}{'Manual':>12}{'Gradle':>12}")
    for label in dict.fromkeys(row[1] for row in rows):
        values = []
        for mode in ("full", "manual", "gradle"):
            times = [float(r[4]) for r in rows if r[1] == label and r[3] == mode and r[4]]
            values.append(f"{statistics.median(times):.3f}" if times else "—")
        print(f"{label:<16}" + "".join(f"{v:>12}" for v in values))
    print(f"CSV and logs: {logs.relative_to(ROOT)}")


def api_demo():
    """Demonstrate why timestamp-only/selective javac is unsafe."""
    with tempfile.TemporaryDirectory(prefix="viscosity-api-") as tmp:
        project = Path(tmp)
        src = project / "src/main/java"
        out = project / "out"
        src.mkdir(parents=True)
        out.mkdir()
        provider = src / "Calculator.java"
        caller = src / "Main.java"
        provider.write_text("class Calculator { int price() { return 42; } }\n")
        caller.write_text("class Main { public static void main(String[] args) { "
                          "int price = new Calculator().price(); "
                          "System.out.println(price); } }\n")
        (project / "settings.gradle").write_text("rootProject.name = 'api-demo'\n")
        shutil.copyfile(ROOT / "build.gradle", project / "build.gradle")
        execute(["javac", "-d", str(out), str(provider), str(caller)], cwd=project)
        _, result = execute(["java", "-cp", str(out), "Main"], cwd=project)
        print("Before change:", result.strip())
        gradle = ["gradle", "--offline", "--console=plain", "compileJava"]
        execute(gradle, cwd=project)
        provider.write_text('class Calculator { String price() { return "42"; } }\n')
        execute(["javac", "-cp", str(out), "-d", str(out), str(provider)], cwd=project)
        _, result = execute(["java", "-cp", str(out), "Main"], cwd=project,
                            expected_failure=True)
        if "NoSuchMethodError" not in result:
            raise SystemExit("Expected NoSuchMethodError was not found.")
        print("\nManual compilation of Calculator only:\n" + result)
        _, result = execute(gradle, cwd=project, expected_failure=True)
        if "incompatible types" not in result:
            print(result)
            raise SystemExit("Expected Java type-checking error was not found.")
        print("Gradle recompiles the affected caller and detects the incompatible API:\n" + result)
        caller.write_text(caller.read_text().replace("int price", "String price"))
        execute(gradle, cwd=project)
        _, result = execute(["java", "-cp", str(project / "build/classes/java/main"),
                             "Main"], cwd=project)
        print("After updating caller and rebuilding:", result.strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    g = sub.add_parser("generate", help="replace generated classes and clear build outputs")
    g.add_argument("--classes", type=int, default=1000)
    m = sub.add_parser("modify", help="change first N generated method bodies")
    m.add_argument("--count", type=int, default=1)
    for mode in ("full", "manual-init", "gradle", "api-demo", "reset"):
        sub.add_parser(mode)
    manual = sub.add_parser("manual", help="compile first N classes explicitly")
    manual.add_argument("--count", type=int, required=True)
    b = sub.add_parser("benchmark", help="fresh, repeatable comparison with CSV and logs")
    b.add_argument("--classes", type=int, default=1000)
    b.add_argument("--changes", type=int, nargs="+", default=[0, 1, 10, 100])
    b.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.command == "generate":
        generate(args.classes)
    elif args.command == "modify":
        modify(args.count)
    elif args.command == "benchmark":
        benchmark(args.classes, args.changes, args.repeats)
    elif args.command == "api-demo":
        api_demo()
    elif args.command == "reset":
        clear_outputs()
        print("Build outputs cleared; generated sources and results retained.")
    elif args.command == "manual-init":
        compile_mode("manual")
    elif args.command == "manual":
        seconds, _, details = compile_mode("manual", args.count)
        if seconds is None:
            print(details)
    else:
        compile_mode(args.command)


if __name__ == "__main__":
    main()
