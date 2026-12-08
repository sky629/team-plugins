#!/usr/bin/env python3
"""머지된 PR 의 리뷰 기록을 모아, 자동 머지 표시가 실제 결과와 맞았는지 센다. review-pr 스킬.

사용법:
  python3 review-stats.py [--repo OWNER/NAME] [--limit N]

--repo 를 주지 않으면 현재 폴더의 레포를 gh repo view 로 정한다.

render-report.py 는 요약 리뷰 본문 끝에 기록 주석(review-pr-record)을 남긴다. 이 스크립트는 최근에 머지된 PR N개에서
그 주석을 읽고, 자동 머지 표시와 위험 등급마다 아래 결과를 센다.
  수정 요청     기록을 남긴 리뷰가 아닌 사람의 리뷰가 CHANGES_REQUESTED 를 냈다. 봇 계정의 리뷰는 세지 않는다
  리뷰 뒤 변경  머지된 head 가 기록의 head 와 다르다
  되돌림        머지된 다른 PR 의 본문이 「Reverts OWNER/NAME#N」 을 적었다

되돌림은 같은 N개 안에 있는 되돌림 PR 만 찾는다. 기록이 없는 PR 은 수만 센다.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter

RECORD_RE = re.compile(r"<!-- review-pr-record (\{.*?\}) -->", re.DOTALL)
RECORD_KEYS = {"head", "tier", "auto_merge"}
OUTCOMES = ["수정 요청", "리뷰 뒤 변경", "되돌림"]


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def record_of(reviews: list[dict]) -> dict | None:
    """리뷰 목록에서 가장 늦게 제출된 기록 주석을 읽는다. 기록으로 읽히지 않는 글자는 건너뛴다."""
    found = None
    for review in sorted(reviews, key=lambda x: x.get("submitted_at") or ""):
        for match in RECORD_RE.finditer(review.get("body") or ""):
            try:
                data = json.loads(match.group(1))
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict) and RECORD_KEYS <= data.keys():
                found = data
    return found


def outcomes_of(pr: dict, reviews: list[dict], record: dict, reverted: set[int]) -> list[str]:
    out = []
    people = [x for x in reviews if (x.get("user") or {}).get("type") != "Bot"]
    if any(x.get("state") == "CHANGES_REQUESTED" and not RECORD_RE.search(x.get("body") or "") for x in people):
        out.append("수정 요청")
    if record["head"] != pr["headRefOid"]:
        out.append("리뷰 뒤 변경")
    if pr["number"] in reverted:
        out.append("되돌림")
    return out


def summarize(rows: list[tuple[dict, list[str]]]) -> list[str]:
    """(기록, 결과 목록) 을 자동 머지 표시와 위험 등급으로 묶어 표의 줄로 만든다."""
    total: Counter = Counter()
    hit: Counter = Counter()
    for record, outcomes in rows:
        key = ("가능" if record["auto_merge"] else "불가", record["tier"])
        total[key] += 1
        for name in outcomes:
            hit[key, name] += 1
    lines = ["| 자동 머지 표시 | 위험 등급 | PR 수 | " + " | ".join(OUTCOMES) + " |", "|---|---|---|" + "---|" * len(OUTCOMES)]
    for key in sorted(total):
        lines.append(f"| {key[0]} | {key[1]} | {total[key]} | " + " | ".join(str(hit[key, name]) for name in OUTCOMES) + " |")
    return lines


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", help="OWNER/NAME. 주지 않으면 현재 폴더의 레포")
    ap.add_argument("--limit", type=int, default=100, help="최근에 머지된 PR 몇 개를 볼지")
    args = ap.parse_args(argv)
    repo = args.repo or gh("repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner").strip()

    prs = json.loads(gh("pr", "list", "--repo", repo, "--state", "merged", "--limit", str(args.limit),
                        "--json", "number,body,headRefOid"))
    revert_re = re.compile(r"Reverts\s+" + re.escape(repo) + r"#(\d+)", re.IGNORECASE)
    reverted = {int(n) for pr in prs for n in revert_re.findall(pr["body"] or "")}
    rows, missing = [], 0
    for pr in prs:
        lines = gh("api", f"repos/{repo}/pulls/{pr['number']}/reviews", "--paginate", "--jq", ".[]").splitlines()
        reviews = [json.loads(line) for line in lines if line.strip()]
        record = record_of(reviews)
        if record is None:
            missing += 1
            continue
        rows.append((record, outcomes_of(pr, reviews, record, reverted)))
    print(f"머지된 PR {len(prs)}개 · 기록 있음 {len(rows)}개 · 기록 없음 {missing}개")
    if rows:
        print("\n".join(summarize(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
