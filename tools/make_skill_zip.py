"""Build the Agensi skill zip: SKILL.md at the root plus only what is needed to run VoxIQ.

    python tools/make_skill_zip.py        ->  dist/voxiq-skill-<version>.zip

Tests, samples, eval scripts, docs and anything personal (data/, .env, recordings) are left out.
"""
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INCLUDE = ["SKILL.md", "LICENSE", "README.md", "main.py", ".env.example", "requirements.txt", "requirements-gpu.txt",
           "voxiq/*.py", "voxiq/*.json", "frontend/*.html", "frontend/*.css", "frontend/*.js"]
NEVER = re.compile(r"(^|/)(data|\.venv|__pycache__|tests|samples|eval|docs)/|\.env$|\.(db|wav|m4a|mp3|webm|pdf)$", re.I)


def frontmatter(text: str) -> dict:
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    return dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)


def main() -> int:
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    meta = {k.strip(): v.strip() for k, v in frontmatter(skill).items()}
    if not meta.get("name") or not meta.get("description"):
        print("SKILL.md needs frontmatter with a name and a description.", file=sys.stderr)
        return 1
    if len(meta["description"]) > 1024:
        print(f"SKILL.md description is {len(meta['description'])} characters; keep it under 1024.", file=sys.stderr)
        return 1
    version = re.search(r'^version\s*=\s*"([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)
    files = sorted({p for pattern in INCLUDE for p in ROOT.glob(pattern) if p.is_file()})
    missing = [pattern for pattern in INCLUDE if not any(ROOT.glob(pattern))]
    if missing:
        print("Missing from the repo: " + ", ".join(missing), file=sys.stderr)
        return 1
    out = ROOT / "dist" / f"voxiq-skill-{version}.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            rel = p.relative_to(ROOT).as_posix()
            if NEVER.search(rel):
                print(f"Refusing to package {rel}.", file=sys.stderr)
                return 1
            z.write(p, rel)
    print(f"{out.relative_to(ROOT)}: {len(files)} files, {out.stat().st_size // 1024} KB")
    for p in files:
        print("  " + p.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    sys.exit(main())
