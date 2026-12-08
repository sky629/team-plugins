#!/usr/bin/env python3
"""변경 파일 목록에서 「항상 사람이 보는 경로」 에 맞는 파일을 찾는다. review-pr 스킬 1·9단계.

사용법:
  python3 human-paths.py prN-files.txt prN-human-rules.tsv

맞은 파일마다 「라벨<TAB>경로」 한 줄을 낸다. 규칙 파일은 prepare.sh 가 고른다. 레포 기본 브랜치의
.claude/review-pr-human-paths.tsv 가 있으면 그 목록이고, 없으면 스킬의 reference/human-paths.tsv(기본 목록)다.
레포의 목록 파일을 바꾸는 변경은 맞은 것으로 센다. git 이 따옴표로 묶어 낸 경로와, 보이지 않는 문자나
줄 구분 문자가 든 경로도 해석하지 않고 맞은 것으로 센다.
prepare.sh 가 이 출력을 prN-human-paths.txt 로 남기고, render-report.py 가 같은 함수로 위험 등급을 계산한다.
규칙 파일이 틀리면 틀린 줄을 전부 나열하고 종료 코드 1 로 끝난다.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

UNPARSED = "해석하지 못한 경로"
RULES_FILE_RULE = ("경로 목록", re.compile(r"^\.claude/review-pr-human-paths\.tsv$"))


def load_rules(path: Path) -> tuple[list[tuple[str, re.Pattern]], list[str]]:
    """규칙 파일을 (라벨, 정규식) 목록과 틀린 줄 목록으로 읽는다. 레포의 목록 파일을 가리키는 규칙을 앞에 둔다."""
    rules, problems = [RULES_FILE_RULE], []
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
    """변경 파일 가운데 규칙에 맞는 것을 (라벨, 경로) 로 돌려준다."""
    out = []
    for f in files:
        if f.startswith('"') or not f.isprintable():
            out.append((UNPARSED, "".join(c if c.isprintable() else c.encode("unicode_escape").decode("ascii") for c in f)))
            continue
        for label, pattern in rules:
            if pattern.search(f):
                out.append((label, f))
                break
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 1
    rules, problems = load_rules(Path(argv[1]))
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    for label, path in hits([f for f in Path(argv[0]).read_text(encoding="utf-8").split("\n") if f], rules):
        print(f"{label}\t{path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
