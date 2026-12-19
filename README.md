# Java Viscosity Lab
### Full vs. Manual vs. Automated Incremental Compilation

A hands-on experiment for software design, component-based development, and software engineering courses. It demonstrates **viscosity of the development environment**: an inefficient build process can encourage developers to skip compilation checks and other good practices.

## Learning objectives

- Compare full compilation with manual and automated incremental compilation.
- Measure actual wall-clock build time and observe which class files are rewritten.
- Explain why manually selecting only modified Java files can be unsafe.
- Connect build automation, dependency analysis, and fast feedback to reduced environmental viscosity.

## Requirements

| Environment | What you need on your own computer |
| --- | --- |
| GitHub Codespaces | A GitHub account and a browser |
| Local Docker | Git and Docker Desktop (or Docker Engine with Compose v2) |

Java, Python, and Gradle **do not need to be installed on the host**. Both environments use the same Dockerfile with JDK 21, Gradle 8.14.3, Python 3 and Git. The first container build requires internet access and may take several minutes. The lab itself uses no external Java dependencies and runs Gradle offline.

## Publish this starter repository on GitHub

If you received a ZIP instead of a clone URL, extract it, create an empty repository named **java-viscosity-lab** on GitHub (do not initialize it with a README), and run these commands from the extracted folder using Git on your host:

```bash
git init -b main
git add .
git commit -m "Add Java viscosity lab"
git remote add origin https://github.com/YOUR-USERNAME/java-viscosity-lab.git
git push -u origin main
```

Replace YOUR-USERNAME with your GitHub username. Authenticate when Git prompts you. Then follow the Codespaces instructions below. Choose the repository visibility appropriate for your class.

## 1. Start the environment

### Option A — GitHub Codespaces

1. Open the repository on GitHub.
2. Select **Code → Codespaces → Create codespace on main**.
3. Wait for the dev container to finish building.
4. Open the terminal in the Codespace. Commands below run inside that terminal.

### Option B — Docker Desktop / Docker Engine

Start Docker Desktop (if applicable). Clone this repository using its GitHub clone URL, then open a terminal in the cloned directory:

```bash
git clone <YOUR-REPOSITORY-URL>
cd java-viscosity-lab
docker compose build
docker compose run --rm lab
```

The last command opens a Bash shell in the container. Run all lab commands there. Source files and results remain in the cloned folder through the bind mount. Type `exit` to leave the container. Re-enter using `docker compose run --rm lab`.

On Linux the image runs as the non-root `gradle` user (normally UID 1000). If the mounted checkout is not writable, use a checkout owned by that UID or use VS Code Dev Containers, which can align the container user's UID with your local account. Do not make the project world-writable.

**Optional:** If VS Code and the Dev Containers extension are installed locally, open this folder and select **Dev Containers: Reopen in Container**. The same configuration used by Codespaces works locally.

### Verify your tools (inside the container)

```bash
java -version
javac -version
python3 --version
gradle --version
```

## 2. Repository structure

```text
java-viscosity-lab/
├── .devcontainer/
│   └── devcontainer.json     # Codespaces / VS Code Dev Containers
├── Dockerfile               # Shared JDK, Python and Gradle image
├── compose.yaml             # Local Docker shell
├── build.gradle              # Java plugin and incremental compilation
├── settings.gradle
├── gradle.properties         # Disable build cache for this experiment
├── scripts/
│   ├── lab.py                # Generator, timing, demonstrations, CSV
│   └── smoke.sh              # Quick end-to-end smoke run
└── README.md
```

The scripts create these ignored directories during the experiment:

- `src/main/java/lab/generated/` — synthetic Java sources
- `out/full/` — full javac output
- `out/manual/` — manual incremental javac output
- `build/classes/java/main/` — Gradle output
- `results/` — benchmark CSV and logs

Do not put personal work or handwritten code in the generated directory. The generate/benchmark commands replace it and clear build outputs. Results are retained.

## 3. Quick start — run the entire benchmark

Inside the container:

```bash
python3 scripts/lab.py benchmark
```

This generates 1,000 independent Java classes, warms the Gradle daemon, performs an initial compilation with all three approaches, and runs three trials for each change count (0, 1, 10 and 100). Each trial edits the **same sources** for all three approaches, which use independent output directories. A median timing table is printed and CSV/logs are saved under `results/`. The most recent completed CSV is also copied to `results/benchmark.csv`.

For a shorter smoke experiment:

```bash
python3 scripts/lab.py benchmark --classes 100 --changes 0 1 10 --repeats 1
```

To run the short benchmark and the dependency demonstration together:

```bash
bash scripts/smoke.sh
```

For a larger experiment:

```bash
python3 scripts/lab.py benchmark --classes 3000 --changes 0 1 10 100 1000 --repeats 5
```

No fixed performance figures are promised. Results depend on CPU, memory, disk, virtualization, daemon state and project size. Gradle may be slower than javac on very small projects.

## 4. Guided experiment — compare three approaches

### Step 1: Generate a clean project

```bash
python3 scripts/lab.py generate --classes 1000
```

Each generated class contains a small calculation, for example:

```java
package lab.generated;

public class Component00000 {
    public int calculate(int value) {
        return value + 0;
    }
}
```

These independent classes deliberately isolate the effect of compilation scope. A separate experiment below introduces dependencies.

### Step 2: Initial compilation

Warm the Gradle daemon first (not part of the timing):

```bash
gradle --offline help
python3 scripts/lab.py full
python3 scripts/lab.py manual-init
python3 scripts/lab.py gradle
```

Record the elapsed seconds and class-file count shown by each command. The first Gradle compilation may include configuration and compiler-worker startup overhead.

### Step 3: No changes

```bash
python3 scripts/lab.py full
python3 scripts/lab.py manual --count 0
python3 scripts/lab.py gradle
```

The full approach still sends all source files to javac. The manual approach explicitly skips its command because the developer knows nothing has changed. Gradle should normally report `UP-TO-DATE` without being told which files changed.

### Step 4: Modify one class

```bash
python3 scripts/lab.py modify --count 1
python3 scripts/lab.py full
python3 scripts/lab.py manual --count 1
python3 scripts/lab.py gradle
```

The modification changes a method body, not its signature. Full compilation sends all 1,000 source files to javac; manual compilation sends only the first file; Gradle determines which files require compilation.

### Step 5: Modify more classes

Repeat the same procedure for 10 and then 100 classes:

```bash
python3 scripts/lab.py modify --count 10
python3 scripts/lab.py full
python3 scripts/lab.py manual --count 10
python3 scripts/lab.py gradle

python3 scripts/lab.py modify --count 100
python3 scripts/lab.py full
python3 scripts/lab.py manual --count 100
python3 scripts/lab.py gradle
```

The modifier always changes the first N generated files. The manual compiler assumes the developer identified those same files. If you make additional edits by hand, it will not automatically detect them.

### What are the underlying commands?

The script uses a javac argument file (to accommodate many paths) but the equivalent Bash commands are:

```bash
# Full compilation
mkdir -p out/full
javac -cp out/full -d out/full src/main/java/lab/generated/*.java

# Manual initial compilation (required before selective builds)
mkdir -p out/manual
javac -cp out/manual -d out/manual src/main/java/lab/generated/*.java

# Manual selective compilation (one selected class)
javac -cp out/manual -d out/manual src/main/java/lab/generated/Component00000.java

# Automated incremental compilation
gradle --offline --console=plain --info compileJava
```

**Do not run `gradle clean compileJava` between incremental trials.** This removes outputs needed for incremental compilation. Use `reset` only when you intend to restart the experiment.

## 5. Dependency experiment — when manual incremental compilation breaks

Run:

```bash
python3 scripts/lab.py api-demo
```

The script builds an isolated temporary Java project where Main calls Calculator:

```java
class Calculator {
    int price() { return 42; }
}

class Main {
    public static void main(String[] args) {
        int price = new Calculator().price();
        System.out.println(price);
    }
}
```

The script changes Calculator's return type from `int` to `String`. It compiles only Calculator with javac and attempts to run the old Main.class. The expected result is `NoSuchMethodError`.

Then Gradle is invoked on its separate existing build. It detects an affected caller and reports a Java compilation error. Finally, the script updates Main to use String and verifies that a rebuilt program runs successfully. Both errors are intentional; the script checks that the expected failures occur and uses a temporary directory so it does not alter the benchmark sources.

Discuss why comparing only timestamps of edited source files is not enough to safely maintain a large Java project.

## 6. Record and interpret results

| Scenario | Full javac (s) | Manual javac (s) | Gradle (s) |
| --- | ---: | ---: | ---: |
| Initial compilation | | | |
| No changes | | N/A (explicit skip) | |
| Change 1 class | | | |
| Change 10 classes | | | |
| Change 100 classes | | | |

The benchmark measures process wall-clock time, including startup and captured logging overhead, but excludes source generation, mutation, output snapshots, and CSV writing. Class-file counts are based on differences in SHA-256 content or modification time between snapshots. They indicate outputs created or observably changed, not exact compiler-internal counts. Very coarse filesystem timestamps may undercount identical rewrites. Initial compilation is recorded once; later scenarios use the median of repeated trials. Execution order rotates between trials. This is a teaching demonstration, not a rigorous compiler performance study.

The default build keeps Gradle's daemon and incremental compilation enabled, disables its task-output build cache, and does not use configuration caching; this helps separate incremental compilation from cache hits. Gradle may decide to recompile more files where changes affect dependencies.

### Discussion questions

1. Why is full compilation wasteful if only one independent class changes?
2. Why can manual selective compilation be incorrect even though javac exits successfully?
3. Why is a reliable automatically selected compilation scope preferable to guessing?
4. How would slow builds encourage a developer to bypass checks?
5. When might full compilation still be appropriate?
6. Why is the manual no-change observation not directly comparable to Gradle's automatic check?
7. How does Gradle reduce environmental viscosity without changing the application's design?
8. Can Makefiles, build scripts, or other tools also reduce environmental viscosity?

### Key conclusion

The bad smell is **not javac itself**. A cumbersome, slow or unreliable workflow makes the correct development practice harder to follow. Automated dependency-aware compilation reduces that friction. A manual selective build might be faster in a trivial scenario but cannot generally guarantee safe output.

## 7. Script reference

```bash
python3 scripts/lab.py --help
python3 scripts/lab.py benchmark --help
python3 scripts/lab.py generate --classes 1000
python3 scripts/lab.py modify --count 1
python3 scripts/lab.py full
python3 scripts/lab.py manual-init
python3 scripts/lab.py manual --count 1
python3 scripts/lab.py gradle
python3 scripts/lab.py api-demo
python3 scripts/lab.py benchmark --classes 1000 --changes 0 1 10 100 --repeats 3
python3 scripts/lab.py reset
```

`reset` clears compilation outputs but retains generated source files and benchmark results. Run `generate` to restore baseline source content.

## References

- Robert C. Martin, *Agile Software Development: Principles, Patterns, and Practices*, 2003 (design smells, including viscosity).
- [Gradle Java Plugin — Incremental Java compilation](https://docs.gradle.org/8.14.3/userguide/java_plugin.html#sec:incremental_compile)
- [Gradle official Docker images](https://hub.docker.com/_/gradle)
- [GitHub Codespaces documentation](https://docs.github.com/en/codespaces)
