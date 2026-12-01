"""skills/ 아래 Skill들을 Claude에 올릴 수 있는 .skill 파일로 묶는다. 외부 라이브러리 없음.

실행: python3 tools/package_skills.py            → dist/<이름>.skill (전부)
      python3 tools/package_skills.py proposal-draft   (하나만)

검사(하나라도 걸리면 묶지 않음)
- SKILL.md 맨 위 frontmatter에 name·description이 있고, name이 폴더 이름과 같은지
- description에 ": "(콜론+공백)가 없는지 — YAML이 깨져 Claude가 Skill을 못 읽는다
- 파일 이름이 모두 영문·숫자·기호인지 — 한글 이름은 묶음 안에서 깨질 수 있다
빠지는 것: __pycache__, .DS_Store, README.md, evals/
"""

import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
DIST = ROOT / "dist"
SKIP_DIRS = {"__pycache__", "evals"}
SKIP_FILES = {".DS_Store", "README.md"}


def check(skill: Path) -> list[str]:
    errors = []
    md = skill / "SKILL.md"
    if not md.is_file():
        return ["SKILL.md 없음"]
    text = md.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return ["SKILL.md 맨 위에 --- 로 감싼 frontmatter 없음"]
    fm = dict(re.findall(r"^(\w+):\s*(.*)$", m.group(1), re.M))
    if fm.get("name") != skill.name:
        errors.append(f"name({fm.get('name')!r})이 폴더 이름({skill.name!r})과 다름")
    desc = fm.get("description", "")
    if not desc:
        errors.append("description 없음")
    elif ": " in desc:
        errors.append("description에 ': ' 가 있음 — '예를 들어' 등으로 바꾸기")
    for f in files(skill):
        rel = f.relative_to(skill).as_posix()
        if not rel.isascii():
            errors.append(f"영문이 아닌 파일 이름: {rel}")
    return errors


def files(skill: Path):
    for f in sorted(skill.rglob("*")):
        if f.is_file() and f.name not in SKIP_FILES and not (set(f.relative_to(skill).parts) & SKIP_DIRS):
            yield f


def pack(skill: Path) -> Path:
    DIST.mkdir(exist_ok=True)
    out = DIST / f"{skill.name}.skill"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files(skill):
            z.write(f, f"{skill.name}/{f.relative_to(skill).as_posix()}")
    return out


def main() -> None:
    names = sys.argv[1:] or sorted(p.name for p in SKILLS.iterdir() if (p / "SKILL.md").is_file())
    failed = False
    for name in names:
        skill = SKILLS / name
        errors = check(skill)
        if errors:
            failed = True
            print(f"✗ {name}")
            for e in errors:
                print(f"   - {e}")
            continue
        out = pack(skill)
        print(f"✓ {name} → {out.relative_to(ROOT)} ({out.stat().st_size // 1024}KB, {sum(1 for _ in files(skill))}개 파일)")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
