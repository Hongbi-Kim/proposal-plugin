"""한글 문서 도구(hwpx-mcp)를 이 컴퓨터의 Claude Desktop에 설치·업데이트·삭제한다. Mac·Windows 공통.

Claude Desktop의 Code 탭(환경: 이 컴퓨터)에서 Claude가 실행하는 것을 전제로 한다 — CLAUDE.md 참고.
사람이 직접 실행해도 된다.

  python3 tools/install_hwpx_mcp.py --check                 환경 점검만(아무것도 바꾸지 않음, 결과는 JSON)
  python3 tools/install_hwpx_mcp.py --folder "<초안 폴더>"   설치·업데이트(같은 명령을 다시 실행하면 업데이트)
      [--sources "<자료 폴더>"]  숫자 대조(check_numbers)가 원본을 읽을 드라이브 root 동기화 폴더(읽기만 함).
                                 업데이트할 때 빼면 전에 정한 폴더를 그대로 쓴다
  python3 tools/install_hwpx_mcp.py --uninstall             Claude Desktop 설정에서 등록만 지움

파이썬 3.10 이상이 필요하다. 없으면: uv run --python 3.12 tools/install_hwpx_mcp.py ...
하는 일
  1) hwpx-mcp/.venv 가상환경을 만들고 requirements.txt(버전 고정)를 설치(Windows는 pywin32 포함)
  2) 초안 저장 폴더를 만든다
  3) Claude Desktop 설정 파일을 백업한 뒤 mcpServers 의 'proposal-hwpx' 항목만 추가·교체(다른 항목은 그대로)
  4) 도구가 실제로 뜨는지 확인
종료 코드: 0 성공 · 1 실패 · 2 파이썬 버전 부족
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

NAME = "proposal-hwpx"
ROOT = Path(__file__).resolve().parents[1]
MCP_DIR = ROOT / "hwpx-mcp"
VENV = MCP_DIR / ".venv"
IS_WIN = platform.system() == "Windows"


def say(msg: str) -> None:
    print(msg, flush=True)


def config_path() -> Path:
    if IS_WIN:
        return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "Claude" / "claude_desktop_config.json"
    if platform.system() == "Darwin":
        return Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    return Path.home() / ".config" / "Claude" / "claude_desktop_config.json"


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if IS_WIN else "bin/python")


def drive_folders() -> list[str]:
    """Google Drive 데스크톱 앱의 '내 드라이브' 폴더 후보."""
    out: list[Path] = []
    home = Path.home()
    if platform.system() == "Darwin":
        for d in sorted((home / "Library" / "CloudStorage").glob("GoogleDrive-*")):
            out += [d / "내 드라이브", d / "My Drive"]
    if IS_WIN:
        for letter in "GHIJKLMNOPQRSTUVWXYZ":
            out += [Path(f"{letter}:/내 드라이브"), Path(f"{letter}:/My Drive")]
    out += [home / "Google Drive" / "내 드라이브", home / "Google Drive" / "My Drive", home / "Google Drive"]
    return [str(p) for p in out if p.is_dir()]


def default_folder() -> str:
    return str(Path.home() / "Documents" / "제안초안")


def load_config(path: Path) -> dict:
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8").strip()
    return json.loads(text) if text else {}


def check() -> int:
    cfg_p = config_path()
    try:
        cfg = load_config(cfg_p)
        cfg_ok = True
    except json.JSONDecodeError:
        cfg, cfg_ok = {}, False
    entry = (cfg.get("mcpServers") or {}).get(NAME)
    report = {
        "os": platform.system(),
        "python": platform.python_version(),
        "python_ok": sys.version_info >= (3, 10),
        "repo": str(ROOT),
        "claude_config": str(cfg_p),
        "claude_config_exists": cfg_p.exists(),
        "claude_config_valid_json": cfg_ok,
        "already_installed": bool(entry),
        "current_folder": (entry or {}).get("env", {}).get("PROPOSAL_HWPX_ROOT"),
        "current_source_folder": (entry or {}).get("env", {}).get("PROPOSAL_SOURCE_ROOT"),
        "other_mcp_servers": len([k for k in (cfg.get("mcpServers") or {}) if k != NAME]),  # 이름·값은 보이지 않음(비밀값이 있을 수 있음)
        "google_drive_folders": drive_folders(),
        "default_folder": default_folder(),
        "venv_exists": venv_python().exists(),
    }
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, text=True, **kw)


def install(folder: str, sources: str | None = None) -> int:
    if sys.version_info < (3, 10):
        say(f"✗ 파이썬 {platform.python_version()} — 3.10 이상이 필요합니다. uv 로 실행하세요: uv run --python 3.12 tools/install_hwpx_mcp.py --folder \"{folder}\"")
        return 2

    say("1/4 가상환경 준비")
    if venv_python().exists():
        try:
            out = subprocess.run([str(venv_python()), "-c", "import sys; print(sys.version_info >= (3, 10))"], capture_output=True, text=True, timeout=60)
            if out.stdout.strip() != "True":
                raise RuntimeError
        except Exception:
            shutil.rmtree(VENV)  # 깨졌거나 오래된 가상환경은 새로 만든다
    if not venv_python().exists():
        run([sys.executable, "-m", "venv", str(VENV)])
    run([str(venv_python()), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", str(MCP_DIR / "requirements.txt")])

    say("2/4 초안 저장 폴더")
    target = Path(folder).expanduser()
    target.mkdir(parents=True, exist_ok=True)
    target = target.resolve()
    say(f"   {target}")

    say("3/4 Claude Desktop 설정")
    cfg_p = config_path()
    cfg_p.parent.mkdir(parents=True, exist_ok=True)
    try:
        cfg = load_config(cfg_p)
    except json.JSONDecodeError:
        say(f"✗ 설정 파일이 올바른 JSON이 아닙니다 — 고치지 않았습니다: {cfg_p}")
        return 1
    if cfg_p.exists():
        backup = cfg_p.with_name(f"claude_desktop_config.backup-{time.strftime('%Y%m%d-%H%M%S')}.json")
        shutil.copy2(cfg_p, backup)
        say(f"   백업: {backup.name}")
    env_vars = {"PYTHONPATH": str(MCP_DIR), "PROPOSAL_HWPX_ROOT": str(target)}
    previous = ((cfg.get("mcpServers") or {}).get(NAME) or {}).get("env", {}).get("PROPOSAL_SOURCE_ROOT")
    src = sources or previous
    if src:
        src_path = Path(src).expanduser()
        if not src_path.is_dir():
            say(f"✗ 자료 폴더가 없습니다: {src_path}")
            return 1
        env_vars["PROPOSAL_SOURCE_ROOT"] = str(src_path.resolve())
    cfg.setdefault("mcpServers", {})[NAME] = {
        "command": str(venv_python()),
        "args": ["-m", "proposal_hwpx.server"],
        "env": env_vars,
    }
    tmp = cfg_p.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, cfg_p)
    say(f"   '{NAME}' 등록 (다른 설정 {len(cfg['mcpServers']) - 1}개는 그대로)")
    say(f"   숫자 대조 자료 폴더: {env_vars.get('PROPOSAL_SOURCE_ROOT') or '없음(파일 출처는 판정 불가로 표시됨)'}")

    say("4/4 동작 확인")
    env = dict(os.environ, PYTHONPATH=str(MCP_DIR), PROPOSAL_HWPX_ROOT=str(target))
    probe = "import proposal_hwpx.server as s; print(len(s.mcp._tool_manager.list_tools()))"
    out = subprocess.run([str(venv_python()), "-c", probe], capture_output=True, text=True, env=env, cwd=str(target), timeout=120)
    if out.returncode != 0:
        say("✗ 도구를 불러오지 못했습니다:\n" + out.stderr[-1500:])
        return 1
    say(f"   도구 {out.stdout.strip()}개 확인" + (" (Windows 한글 실시간 도구 포함)" if IS_WIN else ""))
    say("✓ 설치 완료 — Claude Desktop을 완전히 종료했다가 다시 켜 주세요.")
    return 0


def uninstall() -> int:
    cfg_p = config_path()
    cfg = load_config(cfg_p)
    if NAME not in (cfg.get("mcpServers") or {}):
        say("등록돼 있지 않습니다.")
        return 0
    shutil.copy2(cfg_p, cfg_p.with_name(f"claude_desktop_config.backup-{time.strftime('%Y%m%d-%H%M%S')}.json"))
    del cfg["mcpServers"][NAME]
    cfg_p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    say("✓ Claude Desktop 설정에서 지웠습니다(초안 폴더·파일은 그대로). Desktop을 다시 켜 주세요.")
    return 0


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    args = sys.argv[1:]
    if "--check" in args:
        return check()
    if "--uninstall" in args:
        return uninstall()
    if "--folder" in args and args.index("--folder") + 1 < len(args):
        sources = args[args.index("--sources") + 1] if "--sources" in args and args.index("--sources") + 1 < len(args) else None
        try:
            return install(args[args.index("--folder") + 1], sources)
        except subprocess.CalledProcessError as e:
            say(f"✗ 명령 실패: {' '.join(map(str, e.cmd))}")
            return 1
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
