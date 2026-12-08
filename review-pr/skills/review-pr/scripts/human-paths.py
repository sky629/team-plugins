#!/usr/bin/env python3
"""변경 파일 목록에서 「항상 사람이 보는 경로」 에 맞는 파일을 찾는다. review-pr 스킬 1·9단계.

사용법:
  python3 human-paths.py prN-files.txt

맞은 파일마다 「라벨<TAB>경로」 한 줄을 낸다. 규칙은 레포의 .claude/review-pr-human-paths.tsv 에서 읽고,
그 파일이 없으면 스킬의 reference/human-paths.tsv(기본 목록)에서 읽는다.
prepare.sh 가 이 출력을 prN-human-paths.txt 로 남기고, render-report.py 가 같은 함수로 위험 등급을 계산한다.
규칙 파일이 틀리면 틀린 줄을 전부 나열하고 종료 코드 1 로 끝난다.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

DEFAULT_RULES = Path(__file__).resolve().parent.parent / "reference" / "human-paths.tsv"
REPO_RULES = ".claude/review-pr-human-paths.tsv"
TEST_FILE_RE = re.compile(r"(^|/)(tests|__tests__|e2e)/|(^|/)test_[^/]+\.py$|\.(test|spec)\.[jt]sx?$")


def rules_file() -> Path:
    """레포의 목록이 있으면 그 파일을, 없으면 스킬의 기본 목록을 돌려준다."""
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], check=False, capture_output=True, text=True).stdout.strip()
    repo_rules = Path(top) / REPO_RULES
    return repo_rules if top and repo_rules.exists() else DEFAULT_RULES


def load_rules() -> tuple[list[tuple[str, re.Pattern]], list[str]]:
    """규칙 파일을 (라벨, 정규식) 목록과 틀린 줄 목록으로 읽는다."""
    rules, problems = [], []
    path = rules_file()
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        label, _, pattern = line.partition("\t")
        if not label.strip() or not pattern.strip():
            problems.append(f"{path.name}:{n}: 「라벨<TAB>정규식」 꼴이어야 한다")
            continue
        try:
            rules.append((label.strip(), re.compile(pattern.strip())))
        except re.error as e:
            problems.append(f"{path.name}:{n}: 정규식이 틀렸다: {e}")
    return rules, problems


def hits(files: list[str], rules: list[tuple[str, re.Pattern]]) -> list[tuple[str, str]]:
    """변경 파일 가운데 규칙에 맞는 것을 (라벨, 경로) 로 돌려준다. 테스트 파일은 맞추지 않는다."""
    out = []
    for f in files:
        if TEST_FILE_RE.search(f):
            continue
        for label, pattern in rules:
            if pattern.search(f):
                out.append((label, f))
                break
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 1
    rules, problems = load_rules()
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    for label, path in hits(Path(argv[0]).read_text(encoding="utf-8").split(), rules):
        print(f"{label}\t{path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
