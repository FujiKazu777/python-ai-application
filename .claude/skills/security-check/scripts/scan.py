"""AIライティングツールの機械的なセキュリティチェック。

標準ライブラリだけで動き、ファイルは一切変更しない。
見つけた秘密情報は先頭と末尾だけを残して伏せ字にして出力する。

使い方: python scan.py [対象ディレクトリ]   （省略時はカレントディレクトリ）
"""

import re
import stat
import subprocess
import sys
import tomllib
from pathlib import Path

SKIP_DIRS = {".venv", "__pycache__", ".pytest_cache", ".git", "node_modules", ".claude", ".agents"}
SKIP_FILES = {"uv.lock"}
# .env は秘密を置く正しい場所なので、中身の検査対象から外す（権限と .gitignore は別途見る）。
SECRET_HOME = {".env"}

SECRET_PATTERNS = [
    ("Google APIキー（AIza形式）", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("Google APIキー（AQ.形式）", re.compile(r"AQ\.[0-9A-Za-z_\-]{30,}")),
    ("Anthropic/OpenAI系のキー", re.compile(r"sk-(?:ant-)?[0-9A-Za-z_\-]{20,}")),
    ("ハードコードされたキー", re.compile(
        r"""(?i)(?:api[_-]?key|secret|token|password)\s*[:=]\s*["']([^"'\s]{16,})["']""")),
]

RISKY_CODE = [
    ("unsafe_allow_html=True（AI出力のHTMLがそのまま描画される）", re.compile(r"unsafe_allow_html\s*=\s*True")),
    ("st.html / components.html（任意HTMLの描画）", re.compile(r"\bst\.html\(|components\.(?:v1\.)?html\(")),
    ("eval / exec", re.compile(r"(?<![\w.])(?:eval|exec)\(")),
    ("シェル実行（os.system / subprocess / shell=True）", re.compile(r"os\.system\(|subprocess\.|shell\s*=\s*True")),
    ("pickle の読み込み", re.compile(r"pickle\.loads?\(")),
    ("APIキーを print / log / 画面に出している可能性", re.compile(
        r"(?:print|logging\.\w+|logger\.\w+|st\.(?:write|text|code|markdown|info|error))\([^)]*api_key")),
    ("外部通信ライブラリ（requests / httpx / urllib）", re.compile(r"^\s*(?:import|from)\s+(?:requests|httpx|urllib)", re.M)),
    ("データベース（sqlite3 / sqlalchemy）", re.compile(r"^\s*(?:import|from)\s+(?:sqlite3|sqlalchemy)", re.M)),
]


def mask(secret: str) -> str:
    return secret[:4] + "…" + secret[-2:] if len(secret) > 8 else "****"


def iter_files(root: Path):
    for path in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        if path.is_file() and path.name not in SKIP_FILES:
            yield path


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None


def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    findings: list[str] = []

    def add(level: str, where: str, message: str) -> None:
        findings.append(f"[{level}] {where}: {message}")

    for path in iter_files(root):
        rel = path.relative_to(root).as_posix()
        text = read_text(path)
        if text is None:
            continue
        if path.name not in SECRET_HOME:
            for label, pattern in SECRET_PATTERNS:
                for m in pattern.finditer(text):
                    value = m.group(1) if m.groups() else m.group(0)
                    add("要確認-秘密情報", f"{rel}:{line_of(text, m.start())}", f"{label} らしき値 {mask(value)}")
        if path.suffix == ".py" and "tests" not in path.relative_to(root).parts:
            for label, pattern in RISKY_CODE:
                for m in pattern.finditer(text):
                    add("要確認-コード", f"{rel}:{line_of(text, m.start())}", label)

    # .env.example は公開前提のひな形。値が入っていたら、本物かどうかに関係なく報告する。
    example = root / ".env.example"
    if example.exists():
        for i, line in enumerate((read_text(example) or "").splitlines(), 1):
            key, sep, value = line.partition("=")
            if sep and value.strip() and not line.lstrip().startswith("#"):
                add("要確認-秘密情報", f".env.example:{i}", f"{key.strip()} に値が入っている {mask(value.strip())}")

    # .gitignore と .env の扱い
    gitignore = root / ".gitignore"
    ignored = (read_text(gitignore) or "").splitlines() if gitignore.exists() else []
    if not any(line.strip() in {".env", "/.env", ".env*", "*.env"} for line in ignored):
        add("要確認-設定", ".gitignore", ".env が除外されていない")
    env = root / ".env"
    if env.exists():
        mode = stat.S_IMODE(env.stat().st_mode)
        if mode & 0o077:
            add("要確認-設定", ".env", f"他のユーザーも読める権限になっている（{oct(mode)}）。chmod 600 を推奨")
    tracked = subprocess.run(
        ["git", "-C", str(root), "ls-files", "--error-unmatch", ".env"],
        capture_output=True, text=True,
    )
    if tracked.returncode == 0:
        add("要確認-秘密情報", ".env", "git の管理対象になっている（履歴に残っている可能性）")

    # Streamlit の待ち受けアドレス。未設定だと全インターフェースで待ち受けるため、同じLANから開ける。
    address = None
    config = root / ".streamlit" / "config.toml"
    if config.exists():
        try:
            data = tomllib.loads(read_text(config) or "")
        except tomllib.TOMLDecodeError as error:
            add("要確認-設定", ".streamlit/config.toml", f"TOMLとして読めない（{error}）")
            data = {}
        server = data.get("server", {})
        address = server.get("address")
        if server.get("enableXsrfProtection") is False:
            add("要確認-設定", ".streamlit/config.toml", "enableXsrfProtection が無効")
        if server.get("enableCORS") is False:
            add("要確認-設定", ".streamlit/config.toml", "enableCORS が無効")
    if address not in {"localhost", "127.0.0.1", "::1"}:
        shown = address or "未設定（全インターフェースで待ち受け）"
        add("要確認-設定", ".streamlit/config.toml", f"server.address = {shown}。同じネットワークの他人がアプリと .env のAPIキーを使える")

    print(f"対象: {root}")
    if findings:
        print(f"機械チェックの検出 {len(findings)} 件（重大度と誤検知かどうかは中身を読んで判断すること）")
        print("\n".join(findings))
    else:
        print("機械チェックの検出 0 件")


if __name__ == "__main__":
    main()
