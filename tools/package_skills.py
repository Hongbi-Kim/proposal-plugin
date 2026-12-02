"""skills/ 아래 Skill들을 Claude에 올릴 수 있는 .skill 파일로 묶는다. 외부 라이브러리 없음.

실행: python3 tools/package_skills.py            → dist/<이름>.skill (전부) + dist/proposal-plugin-<버전>.zip (3개 묶음)
      python3 tools/package_skills.py proposal-draft   (하나만, 묶음은 만들지 않음)

묶음 zip은 Claude 플러그인 구조(.claude-plugin/plugin.json + skills/<이름>/)라서 「Skill 업로드」에 하나만 올리면
Skill 3개가 함께 설치된다. 버전은 PLUGIN_VERSION 환경 변수(Release에서 태그) → CHANGELOG 맨 위 순으로 정한다.

검사(하나라도 걸리면 묶지 않음)
- SKILL.md 맨 위 frontmatter에 name·description이 있고, name이 폴더 이름과 같은지
- description에 ": "(콜론+공백)가 없는지 — YAML이 깨져 Claude가 Skill을 못 읽는다
- 파일 이름이 모두 영문·숫자·기호인지 — 한글 이름은 묶음 안에서 깨질 수 있다
빠지는 것: __pycache__, .DS_Store, README.md, evals/

공통 파일: shared/ 의 파일이 원본입니다. 묶기 전에 SHARED 표대로 각 Skill의 references/ 에 복사합니다
(Skill 폴더의 사본을 직접 고치지 말고 shared/ 를 고치세요). --check-shared 는 복사 없이 사본이 원본과 같은지만 봅니다(CI용).
"""

import json
import os
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
DIST = ROOT / "dist"
SKIP_DIRS = {"__pycache__", "evals"}
SKIP_FILES = {".DS_Store", "README.md"}
SHARED_DIR = ROOT / "shared"
PLUGIN_NAME = "proposal-plugin"  # 묶음 zip 이름. 찬희님 플러그인(proposal-ax)과 겹치지 않게
# 공통 파일 → 넣을 Skill
SHARED = {
    "drive-root.md": ["material-request", "proposal-draft", "performance-feedback"],
    "google-chat.md": ["material-request", "proposal-draft"],
}


def sync_shared(check_only: bool = False) -> list[str]:
    """shared/ 원본을 각 Skill references/ 로 복사. check_only면 다른 사본 목록만 돌려준다."""
    diffs = []
    for name, targets in SHARED.items():
        src = (SHARED_DIR / name).read_bytes()
        for skill in targets:
            dst = SKILLS / skill / "references" / name
            if not dst.exists() or dst.read_bytes() != src:
                diffs.append(f"{skill}/references/{name}")
                if not check_only:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(src)
    return diffs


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


def version() -> str:
    """묶음 이름에 붙일 버전. PLUGIN_VERSION(Release에서 태그 이름) → CHANGELOG 맨 위 ## vX.Y.Z 순."""
    v = os.environ.get("PLUGIN_VERSION", "").lstrip("v")
    if not v:
        m = re.search(r"^## v(\d+\.\d+\.\d+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
        v = m.group(1) if m else "0.0.0"
    return v


def pack_plugin(skills: list[Path]) -> Path:
    """Skill 여러 개를 Claude 플러그인 묶음 하나로: .claude-plugin/plugin.json + skills/<이름>/…
    「Skill 업로드」에 이 zip 하나를 올리면 Skill이 모두 설치된다."""
    v = version()
    out = DIST / f"{PLUGIN_NAME}-{v}.zip"
    meta = {
        "name": PLUGIN_NAME,
        "version": v,
        "description": "러닝메이트랩 제안 업무 플러그인: 자료 요청(material-request) · 초안 작성(proposal-draft) · 성과 환류(performance-feedback). 팀 커밋먼트.",
        "author": {"name": "팀 커밋먼트"},
    }
    for old in DIST.glob(f"{PLUGIN_NAME}-*.zip"):
        old.unlink()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(".claude-plugin/plugin.json", json.dumps(meta, ensure_ascii=False, indent=2) + "\n")
        for skill in skills:
            for f in files(skill):
                z.write(f, f"skills/{skill.name}/{f.relative_to(skill).as_posix()}")
    return out


def pack(skill: Path) -> Path:
    DIST.mkdir(exist_ok=True)
    out = DIST / f"{skill.name}.skill"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files(skill):
            z.write(f, f"{skill.name}/{f.relative_to(skill).as_posix()}")
    return out


def main() -> None:
    if "--check-shared" in sys.argv:
        diffs = sync_shared(check_only=True)
        for d in diffs:
            print(f"✗ shared/ 원본과 다름: skills/{d} — python3 tools/package_skills.py 로 다시 복사하세요")
        print("✓ 공통 파일 사본이 원본과 같습니다" if not diffs else "")
        sys.exit(1 if diffs else 0)
    for d in sync_shared():
        print(f"↻ 공통 파일 복사: skills/{d}")
    picked = [a for a in sys.argv[1:] if not a.startswith("--")]
    names = picked or sorted(p.name for p in SKILLS.iterdir() if (p / "SKILL.md").is_file())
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
    if not failed and not picked:
        out = pack_plugin([SKILLS / n for n in names])
        print(f"✓ 묶음 {', '.join(names)} → {out.relative_to(ROOT)} ({out.stat().st_size // 1024}KB)")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
