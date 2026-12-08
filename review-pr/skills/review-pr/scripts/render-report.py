#!/usr/bin/env python3
"""항목 JSON 하나에서 리뷰 산출물 네 파일을 만든다. review-pr 스킬 9·10단계.

사용법:
  python3 render-report.py items.json OUTDIR [ARTIFACT_URL]

입력 형식은 reference/items.md 에 있다. 출력(N 은 items.json 의 pr):
  prN-review.html        report-template.html 과 같은 모양의 보고서
  prN-comments.md        사람이 읽는 코멘트 초안
  prN-review.json        gh api 입력. 첫 리뷰면 요약 본문 + 인라인, 재리뷰면 새 인라인만
  prN-review-body.json   재리뷰일 때만. 요약 본문 PUT 입력 {"body": ...}
  prN-link-comment.md    ARTIFACT_URL 이 있을 때만

위험 등급과 자동 머지 표시는 OUTDIR 에 prepare.sh 가 남긴 세 파일에서도 읽는다:
  prN-files.txt          변경 파일 목록
  prN-human-rules.tsv    항상 사람이 보는 경로의 목록. 변경 파일 목록과 대조한다
  prN-checks.txt         gh pr checks 의 출력

검증이 하나라도 틀리면 파일을 쓰지 않고 틀린 칸을 전부 나열한 뒤 종료 코드 1 로 끝난다.
텍스트 칸에서 `백틱` 은 HTML 의 <code> 로 바뀐다. 그 밖의 HTML 은 전부 이스케이프한다.
HTML 원문을 받는 칸은 둘뿐이다: 그림(SVG)과 dupcheck.py --html 출력.
"""
from __future__ import annotations

import argparse
import datetime
import html
import importlib.util
import json
import re
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

SK = Path(__file__).resolve().parent.parent
TEMPLATE = SK / "report-template.html"

# kind -> (라벨, chip class, 보고서 절 번호)
KINDS = {
    "critical": ("크리티컬", "crit", 2),
    "major": ("메이저", "major", 2),
    "minor": ("마이너", "minor", 5),
    "dup": ("중복", "dup", 3),
    "reuse": ("미재사용", "dup", 3),
    "arch": ("아키텍처", "arch", 4),
    "observation": ("관찰", "obs", 6),
}
KIND_ORDER = list(KINDS)
HOW = ["재현됨", "코드 대조", "git 대조", "계약 검사", "변이 실행", "이전 리뷰 유지", "기존 실패", "결정으로 내림"]
VERDICTS = {"머지 가능": "", "결정 후 머지 가능": " decide", "머지 전 수정 필요": " fix", "구조 재검토 필요": " structure"}
DECIDERS = ["저자", "제품", "인프라"]
PREV_CLASSES = ["구조 원인", "크리티컬", "메이저", "마이너", "중복", "미재사용", "아키텍처", "관찰"]
STATUSES = ["해소", "잔존", "결정으로 내림"]
ACTIONS = ["반영", "기각", "관찰"]
ID_RE = re.compile(r"^[A-Z]+-?\d+$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
REPO_RE = re.compile(r"^[\w.-]+/[\w.-]+$")
DOC_FILE_RE = re.compile(r"\.(md|mdx|rst)$")
SOURCE_DIR_RE = re.compile(r"(^|/)src/")
TEST_FILE_RE = re.compile(r"(^|/)(tests|__tests__|e2e)/|\.(test|spec)\.[jt]sx?$")
AGENT_FILE_RE = re.compile(r"(^|/)\.claude/|(^|/)(CLAUDE|AGENTS)\.md$")
ROUND_LIMIT = 3
RECORD_MARK = "review-pr-record"
MISMATCH_SIDES = ["본문에만 있음", "diff 에만 있음"]
LOW_KINDS = ["문서", "문구", "테스트", "내부 전용", "플래그 뒤 추가"]
HIGH_REASONS = ["되돌릴 수 없는 변경", "권한·테넌트 격리·데이터 누출"]
# 위험 등급 -> 필요한 사람 승인 수
APPROVALS = {"낮음": 0, "보통": 1, "높음": 2}
REPO = ""

H2 = [
    '0. 결정 필요 <span class="sub">(수정 전에 먼저 정한다 · 판정 수 제외)</span>',
    "1. 구조 진단",
    "2. 크리티컬·메이저",
    "3. 중복·미재사용",
    "4. 아키텍처 계약",
    "5. 기타 마이너",
    '6. 관찰 <span class="sub">(판정 수 제외)</span>',
    "7. 재사용을 잘한 곳",
    "8. 검증",
]
TILES = ["결정 필요", "구조 원인", "크리티컬", "메이저", "중복·미재사용", "아키텍처", "기타 마이너", "재현 테스트", "기존 테스트 통과"]


# ---------------------------------------------------------------- 검증 도구

class Problems:
    def __init__(self) -> None:
        self.items: list[str] = []

    def add(self, path: str, msg: str) -> None:
        self.items.append(f"{path}: {msg}")


ALLOWED = {
    "top": "pr repo title base head date change intent risk verdict_note dup_note rereview pr_body_correction structure causes questions items architecture reused verification candidates",
    "change": "files additions deletions src tests note",
    "intent": "change source implementation mismatches",
    "mismatch": "side text item",
    "risk": "low_kinds basis high person_reason revert",
    "high": "reason where text",
    "rereview": "prev_head round previous resolved_inline",
    "previous": "id prev_class status status_note how count",
    "structure": "figure_svg figure_caption note",
    "cause": "id how title rule alt_site root_fix symptom_fix",
    "root_fix": "text in_scope decision",
    "symptom_fix": "text recommended decision",
    "question": "id decider question options opinion prior_chains",
    "option": "name current gains loses remaining",
    "item": "id kind how title where evidence evidence_label rows compare_html figure proposal decision cause question chip_note decided_source regression_of inline",
    "decision": "segment alternatives single_reason basis fitness cost enforcement",
    "fitness": "exists layer resolves",
    "architecture": "lint_imports importlinter_change vocabulary ports extra_rows",
    "verification": "ruff suites checks existing_failures safety resolved_risks mutation repro_tests reviews_seen",
    "suite": "label command passed log detail",
    "safety": "fact ladder log evidence stopped_at",
    "mutation": "checked survived detail log",
    "repro": "file passed total covers log",
    "candidates": "note rows",
    "candidate_row": "source candidate action ref reason",
}


def no_extra(p: Problems, d, kind: str, path: str) -> None:
    if isinstance(d, dict):
        for k in d:
            if k not in ALLOWED[kind].split():
                p.add(f"{path}.{k}", f"알 수 없는 칸이다(오타인가). 허용 칸: {ALLOWED[kind]}")


def _present(d, key):
    return isinstance(d, dict) and key in d and d[key] not in (None, "", [])


def need_str(p: Problems, d, key: str, path: str) -> str:
    v = d.get(key) if isinstance(d, dict) else None
    if not isinstance(v, str) or not v.strip():
        p.add(f"{path}.{key}", "필수 문자열이 없거나 비어 있다")
        return ""
    if "<!--" in v:
        p.add(f"{path}.{key}", "HTML 주석(<!--)이 들어 있다")
    return v.strip()


def opt_str(p: Problems, d, key: str, path: str) -> str:
    if not _present(d, key):
        return ""
    v = d[key]
    if not isinstance(v, str):
        p.add(f"{path}.{key}", "문자열이어야 한다")
        return ""
    return v.strip()


def need_int(p: Problems, d, key: str, path: str, *, minimum: int = 0) -> int:
    v = d.get(key) if isinstance(d, dict) else None
    if isinstance(v, bool) or not isinstance(v, int) or v < minimum:
        p.add(f"{path}.{key}", f"{minimum} 이상의 정수여야 한다")
        return 0
    return v


def need_obj(p: Problems, d, key: str, path: str) -> dict:
    v = d.get(key) if isinstance(d, dict) else None
    if not isinstance(v, dict):
        p.add(f"{path}.{key}", "객체가 필요하다")
        return {}
    return v


def need_list(p: Problems, d, key: str, path: str, *, allow_empty: bool = True) -> list:
    v = d.get(key) if isinstance(d, dict) else None
    if v is None and allow_empty:
        return []
    if not isinstance(v, list) or (not allow_empty and not v):
        p.add(f"{path}.{key}", "비어 있지 않은 배열이 필요하다" if not allow_empty else "배열이어야 한다")
        return []
    return v


def need_rows(p: Problems, d, key: str, path: str, *, allow_empty: bool = True) -> list[tuple[int, dict]]:
    """객체의 배열을 (원래 위치, 객체) 로 돌려준다. 객체가 아닌 원소는 오류로 적고 뺀다."""
    rows = []
    for i, x in enumerate(need_list(p, d, key, path, allow_empty=allow_empty)):
        if isinstance(x, dict):
            rows.append((i, x))
        else:
            p.add(f"{path}.{key}[{i}]", "객체여야 한다")
    return rows


SVG_TAGS = set("svg g defs marker path rect circle ellipse line polyline polygon text tspan title desc "
               "lineargradient radialgradient stop pattern clippath mask symbol use".split())
COMPARE_TAGS = set("div figure figcaption pre code mark p".split())
COMPARE_CLASSES = {"compare", "measure"}


class MarkupCheck(HTMLParser):
    def __init__(self, tags: set[str], svg: bool) -> None:
        super().__init__(convert_charrefs=True)
        self.tags, self.svg, self.bad = tags, svg, []

    def handle_starttag(self, tag, attrs):
        if tag not in self.tags:
            self.bad.append(f"허용하지 않는 태그 <{tag}>")
            return
        for name, value in attrs:
            value = value or ""
            if "<" in value:
                self.bad.append(f"<{tag}> 의 {name} 값에 < 가 있다(&lt; 로 적어도 거부한다)")
            low = "".join(value.split()).lower()
            if name.startswith("on"):
                self.bad.append(f"<{tag}> 의 이벤트 속성 {name}")
            elif "javascript:" in low or "data:" in low:
                self.bad.append(f"<{tag}> 의 {name} 값에 스크립트·데이터 주소가 있다")
            elif name in ("href", "xlink:href") and not value.startswith("#"):
                self.bad.append(f"<{tag}> 의 {name} 은 문서 안의 #id 만 가리킬 수 있다")
            elif name == "style" and ("url(" in low or "expression(" in low or "@import" in low):
                self.bad.append(f"<{tag}> 의 style 에 외부 참조가 있다")
            elif not self.svg and not (name == "class" and value in COMPARE_CLASSES):
                self.bad.append(f"<{tag}> 의 속성 {name} 은 쓸 수 없다")

    handle_startendtag = handle_starttag


def markup_problems(v: str, tags: set[str], svg: bool) -> list[str]:
    if re.search(r"<!(?!--)|<\?", v):
        return ["CDATA · 선언 · 처리 지시는 쓸 수 없다"]
    check = MarkupCheck(tags, svg)
    check.feed(v)
    check.close()
    return sorted(set(check.bad))


def need_svg(p: Problems, v, path: str) -> str:
    if not isinstance(v, str) or not v.strip():
        p.add(path, "SVG 원문이 필요하다")
        return ""
    v = v.strip()
    if not (v.startswith("<svg") and v.endswith("</svg>")):
        p.add(path, "<svg ...> 로 시작해 </svg> 로 끝나야 한다")
    if "<!--" in v:
        p.add(path, "SVG 안에 HTML 주석(<!--)이 있다")
    for bad in markup_problems(v, SVG_TAGS, svg=True):
        p.add(path, bad)
    return v


def verdict_of(r: dict) -> str:
    """판정은 항목에서 계산한다. 위에서부터 처음 맞는 줄이 판정이다."""
    chains = Counter(x["question"] for x in r["items"] if x["regression_of"] and x["question"])
    if any(q["prior_chains"] + chains[q["id"]] >= 2 for q in r["questions"]):
        return "구조 재검토 필요"
    if any(not c["root"]["in_scope"] and not c["symptom"]["recommended"] for c in r["causes"]):
        return "구조 재검토 필요"
    if r["causes"] or any(x["kind"] in ("critical", "major") for x in r["items"]):
        return "머지 전 수정 필요"
    if r["questions"]:
        return "결정 후 머지 가능"
    return "머지 가능"


def ci_state(checks: str) -> str:
    """gh pr checks 의 출력(이름, 상태, 시간, 주소를 탭으로 나눈 줄)에서 CI 상태를 읽는다."""
    states = Counter(cols[1] for cols in (line.split("\t") for line in checks.splitlines()) if len(cols) > 1)
    failed = states["fail"] + states["cancel"]
    if failed:
        return f"실패 {failed}건"
    if states["pending"]:
        return f"진행 중 {states['pending']}건"
    return "통과" if states["pass"] else "체크 없음"


def tier_of(r: dict) -> str:
    """위험 등급은 기록된 사실에서 계산한다. 위에서부터 처음 맞는 줄이 등급이다."""
    risk = r["risk"]
    if risk["high"]:
        return "높음"
    if r["human_paths"] or not risk["low_kinds"] or risk["person_reason"]:
        return "보통"
    return "낮음"


def open_count(r: dict) -> int:
    """열린 항목 수. 결정 필요와 판정 수의 합이고 관찰은 세지 않는다."""
    c = counts(r)
    return c["q"] + c["cause"] + c["critical"] + c["major"] + c["dup"] + c["reuse"] + c["arch"] + c["minor"]


def review_round(r: dict) -> int:
    return r["rereview"]["round"] if r["rereview"] else 1


def auto_merge_blockers(r: dict) -> list[str]:
    """자동 머지 조건 가운데 충족하지 못한 것. 비어 있으면 「자동 머지 가능」 이다."""
    out = []
    if r["tier"] != "낮음":
        out.append(f"위험 등급 {r['tier']}")
    if open_count(r):
        out.append(f"열린 항목 {open_count(r)}건")
    if r["intent"]["mismatches"]:
        out.append(f"의도 불일치 {len(r['intent']['mismatches'])}건")
    if r["ci"] != "통과":
        out.append(f"CI {r['ci']}")
    return out


def is_doc(f: str) -> bool:
    """문서 파일인가. 에이전트 지시 파일은 문서가 아니다. 소스 폴더 아래의 글은 코드가 읽을 수 있어 README.md 만 문서로 본다."""
    if not DOC_FILE_RE.search(f) or AGENT_FILE_RE.search(f):
        return False
    return not SOURCE_DIR_RE.search(f) or f.rsplit("/", 1)[-1] == "README.md"


def measure(r: dict, out: Path, p: Problems) -> None:
    """OUTDIR 의 변경 파일 목록과 체크 결과에서 위험 등급과 자동 머지 표시를 계산한다."""
    human_paths = load_script("human-paths.py")
    rules_path = out / f"pr{r['pr']}-human-rules.tsv"
    rules = []
    if rules_path.exists():
        rules, rule_problems = human_paths.load_rules(rules_path)
        p.items.extend(rule_problems)
    else:
        p.add(rules_path.name, f"{out} 에 없다. prepare.sh 가 남기는 파일이다")
    texts = {}
    for kind in ("files", "checks"):
        path = out / f"pr{r['pr']}-{kind}.txt"
        try:
            texts[kind] = path.read_text(encoding="utf-8")
        except OSError:
            p.add(path.name, f"{out} 에 없다. prepare.sh 가 남기는 파일이다")
            texts[kind] = ""
    files = [f for f in texts["files"].split("\n") if f]
    checkable = {"문서": is_doc, "테스트": TEST_FILE_RE.search}
    kinds = r["risk"]["low_kinds"]
    if kinds and all(k in checkable for k in kinds):
        stray = [f for f in files if not any(checkable[k](f) for k in kinds)]
        if stray:
            more = f" 외 {len(stray) - 5}개" if len(stray) > 5 else ""
            p.add("$.risk.low_kinds", f"{' · '.join(kinds)} 종류에 들지 않는 변경 파일이 있다: {', '.join(stray[:5])}{more}")
    r["human_paths"] = human_paths.hits(files, rules)
    r["ci"] = ci_state(texts["checks"])
    checks = out / f"pr{r['pr']}-checks.txt"
    read_at = datetime.datetime.fromtimestamp(checks.stat().st_mtime, datetime.timezone.utc) if checks.exists() else None
    r["ci_read_at"] = read_at.strftime("%Y-%m-%d %H:%M UTC") if read_at else ""
    r["tier"] = tier_of(r)
    r["blockers"] = auto_merge_blockers(r)


def decision_check(p: Problems, d, path: str) -> dict:
    if not isinstance(d, dict):
        p.add(path, "결정 기록 객체가 필요하다(6항: segment · alternatives · basis · fitness · cost · enforcement)")
        return {}
    no_extra(p, d, "decision", path)
    out = {
        "segment": need_str(p, d, "segment", path),
        "basis": need_str(p, d, "basis", path),
        "cost": need_str(p, d, "cost", path),
        "enforcement": need_str(p, d, "enforcement", path),
    }
    alts = []
    for i, a in enumerate(need_list(p, d, "alternatives", path, allow_empty=False)):
        ap = f"{path}.alternatives[{i}]"
        if isinstance(a, str) and a.strip():
            alts.append({"text": a.strip(), "pick": i == 0})
        elif isinstance(a, dict) and isinstance(a.get("pick"), bool):
            alts.append({"text": need_str(p, a, "text", ap), "pick": a["pick"]})
        else:
            p.add(ap, "문자열(첫째는 채택, 나머지는 기각) 또는 {\"text\": ..., \"pick\": true|false} 여야 한다")
    if alts and not alts[0]["pick"]:
        p.add(f"{path}.alternatives[0]", "첫 줄은 채택이어야 한다")
    out["alternatives"] = alts
    out["single_reason"] = opt_str(p, d, "single_reason", path)
    if len(out["alternatives"]) == 1 and not out["single_reason"]:
        p.add(f"{path}.single_reason", "대안이 하나뿐이면 왜 하나뿐인지 적어야 한다")
    if len(out["alternatives"]) > 1 and out["single_reason"]:
        p.add(f"{path}.single_reason", "대안이 둘 이상이면 쓰지 않는다")
    fit = need_obj(p, d, "fitness", path)
    no_extra(p, fit, "fitness", f"{path}.fitness")
    out["fitness"] = {k: need_str(p, fit, k, f"{path}.fitness") for k in ("exists", "layer", "resolves")}
    return out


# ---------------------------------------------------------------- 정규화

def normalize(raw, p: Problems) -> dict:
    if not isinstance(raw, dict):
        p.add("$", "최상위는 객체여야 한다")
        return {}
    r: dict = {}
    no_extra(p, raw, "top", "$")
    r["pr"] = need_int(p, raw, "pr", "$", minimum=1)
    r["title"] = need_str(p, raw, "title", "$")
    r["repo"] = need_str(p, raw, "repo", "$")
    if r["repo"] and not REPO_RE.match(r["repo"]):
        p.add("$.repo", "owner/name 꼴이어야 한다")
    base = need_obj(p, raw, "base", "$")
    r["base_ref"] = need_str(p, base, "ref", "$.base")
    r["base_sha"] = need_str(p, base, "sha", "$.base")
    r["head"] = need_str(p, raw, "head", "$")
    if r["head"] and not SHA_RE.match(r["head"]):
        p.add("$.head", "소문자 16진수 40자 전체 sha 여야 한다(gh api 의 commit_id 로 쓴다)")
    r["date"] = need_str(p, raw, "date", "$")
    if r["date"] and not re.match(r"^\d{4}-\d{2}-\d{2}$", r["date"]):
        p.add("$.date", "YYYY-MM-DD 형식이어야 한다")
    ch = need_obj(p, raw, "change", "$")
    no_extra(p, ch, "change", "$.change")
    r["change"] = {k: need_int(p, ch, k, "$.change") for k in ("files", "additions", "deletions")}
    r["change_note"] = opt_str(p, ch, "note", "$.change")
    for k in ("src", "tests"):
        if k in ch:
            r["change"][k] = need_int(p, ch, k, "$.change")
    if ("src" in ch) != ("tests" in ch):
        p.add("$.change", "src 와 tests 는 같이 주거나 같이 뺀다")

    r["verdict_note"] = opt_str(p, raw, "verdict_note", "$")
    r["dup_note"] = opt_str(p, raw, "dup_note", "$")

    # 의도
    it = need_obj(p, raw, "intent", "$")
    no_extra(p, it, "intent", "$.intent")
    mismatches = []
    for i, x in need_rows(p, it, "mismatches", "$.intent"):
        xp = f"$.intent.mismatches[{i}]"
        no_extra(p, x, "mismatch", xp)
        if x.get("side") not in MISMATCH_SIDES:
            p.add(f"{xp}.side", f"허용 값: {' | '.join(MISMATCH_SIDES)}")
        mismatches.append({"side": x.get("side"), "text": need_str(p, x, "text", xp), "item": opt_str(p, x, "item", xp)})
    r["intent"] = {
        "change": need_str(p, it, "change", "$.intent"), "source": need_str(p, it, "source", "$.intent"),
        "implementation": need_str(p, it, "implementation", "$.intent"), "mismatches": mismatches,
    }

    # 위험
    rk = need_obj(p, raw, "risk", "$")
    no_extra(p, rk, "risk", "$.risk")
    low_kinds = []
    for k in need_list(p, rk, "low_kinds", "$.risk"):
        if isinstance(k, str) and k in LOW_KINDS:
            low_kinds.append(k)
        else:
            p.add("$.risk.low_kinds", f"「{k}」 는 허용 값이 아니다. 허용 값: {' | '.join(LOW_KINDS)}")
    high = []
    for i, x in need_rows(p, rk, "high", "$.risk"):
        xp = f"$.risk.high[{i}]"
        no_extra(p, x, "high", xp)
        if x.get("reason") not in HIGH_REASONS:
            p.add(f"{xp}.reason", f"허용 값: {' | '.join(HIGH_REASONS)}")
        high.append({"reason": x.get("reason"), "where": need_str(p, x, "where", xp), "text": need_str(p, x, "text", xp)})
    r["risk"] = {
        "low_kinds": low_kinds, "basis": need_str(p, rk, "basis", "$.risk"), "high": high,
        "person_reason": opt_str(p, rk, "person_reason", "$.risk"), "revert": need_str(p, rk, "revert", "$.risk"),
    }

    # 재리뷰
    rr = raw.get("rereview")
    r["rereview"] = None
    if rr is not None:
        if not isinstance(rr, dict):
            p.add("$.rereview", "객체여야 한다")
        else:
            no_extra(p, rr, "rereview", "$.rereview")
            prev = need_str(p, rr, "prev_head", "$.rereview")
            if prev and not re.match(r"^[0-9a-f]{7,40}$", prev):
                p.add("$.rereview.prev_head", "소문자 16진수 7~40자 sha 여야 한다")
            rows = []
            for i, row in need_rows(p, rr, "previous", "$.rereview", allow_empty=False):
                rp = f"$.rereview.previous[{i}]"
                no_extra(p, row, "previous", rp)
                st = row.get("status") if isinstance(row, dict) else None
                pc = row.get("prev_class") if isinstance(row, dict) else None
                if pc not in PREV_CLASSES:
                    p.add(f"{rp}.prev_class", f"허용 값: {' | '.join(PREV_CLASSES)}")
                if st not in STATUSES:
                    p.add(f"{rp}.status", f"허용 값: {' | '.join(STATUSES)}")
                cnt = need_int(p, row, "count", rp) if "count" in row else 1
                if cnt < 1:
                    p.add(f"{rp}.count", "1 이상이어야 한다")
                rows.append({
                    "id": need_str(p, row, "id", rp), "prev_class": pc, "status": st, "count": cnt,
                    "status_note": opt_str(p, row, "status_note", rp), "how": need_str(p, row, "how", rp),
                })
            resolved = []
            for i, x in enumerate(need_list(p, rr, "resolved_inline", "$.rereview")):
                xp = f"$.rereview.resolved_inline[{i}]"
                if not isinstance(x, dict) or isinstance(x.get("id"), bool) or not isinstance(x.get("id"), int):
                    p.add(xp, "{\"id\": 정수, \"note\": 문자열} 이어야 한다")
                else:
                    resolved.append({"id": x["id"], "note": need_str(p, x, "note", xp)})
            round_no = rr.get("round")
            if not isinstance(round_no, int) or isinstance(round_no, bool) or round_no < 2:
                p.add("$.rereview.round", "2 이상의 정수가 필요하다. 재리뷰는 2회째 이상이고, 이전 리뷰의 회차에 1을 더한다")
                round_no = 2
            r["rereview"] = {"prev_head": prev, "round": round_no, "previous": rows, "resolved_inline": resolved}
    r["pr_body_correction"] = opt_str(p, raw, "pr_body_correction", "$")

    # 구조 진단 그림
    st = need_obj(p, raw, "structure", "$")
    no_extra(p, st, "structure", "$.structure")
    r["figure_svg"] = need_svg(p, st.get("figure_svg"), "$.structure.figure_svg")
    r["figure_caption"] = need_str(p, st, "figure_caption", "$.structure")
    r["structure_note"] = opt_str(p, st, "note", "$.structure")

    # 구조 원인
    causes = []
    for i, c in need_rows(p, raw, "causes", "$"):
        cp = f"$.causes[{i}]"
        no_extra(p, c, "cause", cp)
        cid = need_str(p, c, "id", cp)
        if cid and not re.match(r"^원인 [A-Z]$", cid):
            p.add(f"{cp}.id", "「원인 A」 꼴이어야 한다")
        how = c.get("how") if isinstance(c, dict) else None
        how = [how] if isinstance(how, str) else how
        if not isinstance(how, list) or not how or any(h not in HOW for h in how):
            p.add(f"{cp}.how", f"확인 방법 chip 목록이 필요하다. 허용 값: {' | '.join(HOW)}")
            how = []
        root = need_obj(p, c, "root_fix", cp)
        sym = need_obj(p, c, "symptom_fix", cp)
        no_extra(p, root, "root_fix", f"{cp}.root_fix")
        no_extra(p, sym, "symptom_fix", f"{cp}.symptom_fix")
        rootn = {
            "text": need_str(p, root, "text", f"{cp}.root_fix"),
            "in_scope": root.get("in_scope"),
            "decision": decision_check(p, root.get("decision"), f"{cp}.root_fix.decision"),
        }
        if not isinstance(rootn["in_scope"], bool):
            p.add(f"{cp}.root_fix.in_scope", "true(PR 범위 안) 또는 false(범위 밖)")
        recommended = sym.get("recommended", True)
        if not isinstance(recommended, bool):
            p.add(f"{cp}.symptom_fix.recommended", "true 또는 false")
        symn = {"text": need_str(p, sym, "text", f"{cp}.symptom_fix"), "recommended": recommended is not False}
        if symn["recommended"]:
            symn["decision"] = decision_check(p, sym.get("decision"), f"{cp}.symptom_fix.decision")
        elif sym.get("decision") is not None:
            p.add(f"{cp}.symptom_fix.decision", "recommended=false 이면 결정 기록 상자를 두지 않는다")
        causes.append({
            "id": cid, "how": how, "title": need_str(p, c, "title", cp), "rule": need_str(p, c, "rule", cp),
            "alt_site": need_str(p, c, "alt_site", cp), "root": rootn, "symptom": symn,
        })
    r["causes"] = causes

    # 결정 필요
    questions = []
    for i, q in need_rows(p, raw, "questions", "$"):
        qp = f"$.questions[{i}]"
        no_extra(p, q, "question", qp)
        qid = need_str(p, q, "id", qp)
        if qid and not re.match(r"^Q\d+$", qid):
            p.add(f"{qp}.id", "「Q1」 꼴이어야 한다")
        decider = q.get("decider") if isinstance(q, dict) else None
        if decider not in DECIDERS:
            p.add(f"{qp}.decider", f"허용 값: {' | '.join(DECIDERS)}")
        opts = []
        raw_opts = need_list(p, q, "options", qp, allow_empty=False)
        if raw_opts and not 2 <= len(raw_opts) <= 4:
            p.add(f"{qp}.options", "선택지는 2~4개여야 한다")
        for j, o in enumerate(raw_opts):
            op = f"{qp}.options[{j}]"
            if not isinstance(o, dict):
                p.add(op, "객체여야 한다")
                continue
            no_extra(p, o, "option", op)
            rem = o.get("remaining", []) if isinstance(o, dict) else []
            if not isinstance(rem, list) or any(not isinstance(x, str) for x in rem):
                p.add(f"{op}.remaining", "항목 ID 문자열의 배열이어야 한다(없으면 빈 배열)")
                rem = []
            cur = o.get("current", False) if isinstance(o, dict) else False
            if not isinstance(cur, bool):
                p.add(f"{op}.current", "true 또는 false")
                cur = False
            opts.append({
                "name": need_str(p, o, "name", op), "current": cur, "gains": need_str(p, o, "gains", op),
                "loses": need_str(p, o, "loses", op), "remaining": rem,
            })
        if sum(o["current"] for o in opts) > 1:
            p.add(f"{qp}.options", "current 는 하나에만 붙인다")
        prior = q.get("prior_chains", 0)
        if isinstance(prior, bool) or not isinstance(prior, int) or prior < 0:
            p.add(f"{qp}.prior_chains", "0 이상의 정수여야 한다")
            prior = 0
        questions.append({
            "id": qid, "decider": decider, "prior_chains": prior, "question": need_str(p, q, "question", qp), "options": opts,
            "opinion": opt_str(p, q, "opinion", qp) or "의견 없음. 결정자가 고른다",
        })
    r["questions"] = questions

    # 항목
    items = []
    for i, it in need_rows(p, raw, "items", "$"):
        items.append(_item(p, it, f"$.items[{i}]", r))
    items.sort(key=lambda x: KIND_ORDER.index(x["kind"]) if x["kind"] in KIND_ORDER else 99)
    r["items"] = items

    # 아키텍처
    ar = need_obj(p, raw, "architecture", "$")
    no_extra(p, ar, "architecture", "$.architecture")
    r["arch"] = {
        "lint_imports": need_str(p, ar, "lint_imports", "$.architecture"),
        "importlinter_change": need_str(p, ar, "importlinter_change", "$.architecture"),
        "vocabulary": need_str(p, ar, "vocabulary", "$.architecture"),
        "ports": need_str(p, ar, "ports", "$.architecture"),
        "extra_rows": _rows(p, ar.get("extra_rows"), "$.architecture.extra_rows"),
    }

    # 재사용을 잘한 곳
    reused = []
    for i, x in need_rows(p, raw, "reused", "$"):
        reused.append({"where": need_str(p, x, "where", f"$.reused[{i}]"), "what": need_str(p, x, "what", f"$.reused[{i}]")})
    r["reused"] = reused

    # 검증
    v = need_obj(p, raw, "verification", "$")
    vp = "$.verification"
    no_extra(p, v, "verification", vp)
    ver: dict = {"ruff": opt_str(p, v, "ruff", vp), "checks": _rows(p, v.get("checks"), f"{vp}.checks")}
    suites = []
    for i, s in need_rows(p, v, "suites", vp):
        sp = f"{vp}.suites[{i}]"
        no_extra(p, s, "suite", sp)
        suites.append({
            "label": need_str(p, s, "label", sp), "command": need_str(p, s, "command", sp),
            "passed": need_int(p, s, "passed", sp), "log": need_str(p, s, "log", sp), "detail": opt_str(p, s, "detail", sp),
        })
    ver["suites"] = suites
    ef = need_obj(p, v, "existing_failures", vp)
    ver["existing_failures"] = {"count": need_int(p, ef, "count", f"{vp}.existing_failures"), "detail": opt_str(p, ef, "detail", f"{vp}.existing_failures")}
    if ver["existing_failures"]["count"] and not ver["existing_failures"]["detail"]:
        p.add(f"{vp}.existing_failures.detail", "실패가 있으면 테스트 id 와 로그를 적는다")
    sf = need_obj(p, v, "safety", vp)
    no_extra(p, sf, "safety", f"{vp}.safety")
    ladder = need_int(p, sf, "ladder", f"{vp}.safety")
    if not 1 <= ladder <= 5:
        p.add(f"{vp}.safety.ladder", "1~5 의 정수(확신 사다리 단계)")
    ver["safety"] = {
        "fact": need_str(p, sf, "fact", f"{vp}.safety"), "ladder": ladder, "log": opt_str(p, sf, "log", f"{vp}.safety"),
        "evidence": opt_str(p, sf, "evidence", f"{vp}.safety"), "stopped_at": opt_str(p, sf, "stopped_at", f"{vp}.safety"),
    }
    if ladder >= 4 and not ver["safety"]["log"]:
        p.add(f"{vp}.safety.log", "증명된 안전 사실(사다리 4 이상)은 로그 파일 이름이 필요하다")
    if 0 < ladder < 4 and not ver["safety"]["stopped_at"]:
        p.add(f"{vp}.safety.stopped_at", "미증명(사다리 3 이하)이면 어디서 멈췄는지 적는다")
    risks = []
    for i, x in need_rows(p, v, "resolved_risks", vp):
        xp = f"{vp}.resolved_risks[{i}]"
        lad = need_int(p, x, "ladder", xp)
        if lad < 4:
            p.add(f"{xp}.ladder", "「확인하고 해소한 위험」은 사다리 4 이상만 적는다(규칙 14)")
        risks.append({"risk": need_str(p, x, "risk", xp), "how": need_str(p, x, "how", xp), "ladder": lad})
    ver["resolved_risks"] = risks
    mut = v.get("mutation")
    ver["mutation"] = None
    if mut is not None:
        mp = f"{vp}.mutation"
        no_extra(p, mut, "mutation", mp)
        checked, surv = need_int(p, mut, "checked", mp), need_int(p, mut, "survived", mp)
        if surv > checked:
            p.add(f"{mp}.survived", "checked 보다 클 수 없다")
        ver["mutation"] = {"checked": checked, "survived": surv, "detail": opt_str(p, mut, "detail", mp), "log": need_str(p, mut, "log", mp)}
    repros = []
    for i, x in need_rows(p, v, "repro_tests", vp):
        xp = f"{vp}.repro_tests[{i}]"
        no_extra(p, x, "repro", xp)
        passed = need_int(p, x, "passed", xp)
        total = need_int(p, x, "total", xp) if "total" in x else passed
        repros.append({"file": need_str(p, x, "file", xp), "passed": passed, "total": total, "covers": opt_str(p, x, "covers", xp), "log": need_str(p, x, "log", xp)})
    ver["repro_tests"] = repros
    ver["reviews_seen"] = need_str(p, v, "reviews_seen", vp)
    r["ver"] = ver

    # 후보 처리표
    cd = raw.get("candidates") or {}
    no_extra(p, cd, "candidates", "$.candidates")
    rows = []
    for i, x in need_rows(p, cd, "rows", "$.candidates"):
        xp = f"$.candidates.rows[{i}]"
        no_extra(p, x, "candidate_row", xp)
        act = x.get("action") if isinstance(x, dict) else None
        if act not in ACTIONS:
            p.add(f"{xp}.action", f"허용 값: {' | '.join(ACTIONS)}")
        ref, reason = opt_str(p, x, "ref", xp), opt_str(p, x, "reason", xp)
        if act in ("반영", "관찰") and not ref:
            p.add(f"{xp}.ref", f"action={act} 이면 항목 ID(ref)가 필요하다")
        if act == "기각" and not reason:
            p.add(f"{xp}.reason", "action=기각 이면 이유(reason)가 필요하다")
        rows.append({"source": need_str(p, x, "source", xp), "candidate": need_str(p, x, "candidate", xp), "action": act, "ref": ref, "reason": reason})
    r["candidates"] = {"note": opt_str(p, cd, "note", "$.candidates"), "rows": rows}

    _cross(p, r)
    return r


def _rows(p: Problems, v, path: str) -> list[dict]:
    out = []
    for i, x in enumerate(v or []):
        xp = f"{path}[{i}]"
        ok = x.get("ok", True) if isinstance(x, dict) else True
        if not isinstance(ok, bool):
            p.add(f"{xp}.ok", "true 또는 false")
            ok = True
        out.append({"check": need_str(p, x, "check", xp), "result": need_str(p, x, "result", xp), "ok": ok})
    return out


def _item(p: Problems, it, path: str, r: dict) -> dict:
    no_extra(p, it, "item", path)
    kind = it.get("kind")
    if not isinstance(kind, str) or kind not in KINDS:
        p.add(f"{path}.kind", f"허용 값: {' | '.join(KINDS)}")
        kind = "?"
    iid = need_str(p, it, "id", path)
    if iid and not ID_RE.match(iid):
        p.add(f"{path}.id", "「J1」 「M-11」 처럼 대문자 + 번호여야 한다")
    how = it.get("how")
    how = [how] if isinstance(how, str) else how
    if not isinstance(how, list) or not how or any(h not in HOW for h in how):
        p.add(f"{path}.how", f"확인 방법 chip 목록이 필요하다. 허용 값: {' | '.join(HOW)}")
        how = []
    out = {
        "kind": kind, "id": iid, "how": how, "title": need_str(p, it, "title", path), "where": it.get("where"),
        "evidence": opt_str(p, it, "evidence", path), "evidence_label": opt_str(p, it, "evidence_label", path),
        "compare_html": it.get("compare_html"), "proposal": opt_str(p, it, "proposal", path),
        "cause": opt_str(p, it, "cause", path), "question": opt_str(p, it, "question", path),
        "chip_note": opt_str(p, it, "chip_note", path), "decided_source": opt_str(p, it, "decided_source", path),
        "regression_of": it.get("regression_of"), "inline": it.get("inline"), "figure": None, "decision": None, "rows": [],
    }
    for j, xr in need_rows(p, it, "rows", path):
        out["rows"].append({"label": need_str(p, xr, "label", f"{path}.rows[{j}]"), "text": need_str(p, xr, "text", f"{path}.rows[{j}]")})
    w = out["where"]
    if isinstance(w, str):
        w = [w]
    if not isinstance(w, list) or not w or any(not isinstance(x, str) or not x.strip() for x in w):
        p.add(f"{path}.where", "파일:줄 문자열 또는 그 배열이 필요하다")
        w = []
    out["where"] = [x.strip() for x in w]

    for h in how:
        if h in ("결정으로 내림", "기존 실패") and kind != "observation":
            p.add(f"{path}.how", f"「{h}」 는 관찰 항목에만 붙는다(판정 수에 세지 않는다)")
        if h == "이전 리뷰 유지" and r.get("rereview") is None:
            p.add(f"{path}.how", "「이전 리뷰 유지」 는 rereview 가 있을 때만 쓴다")
    if kind in ("critical", "major") and not ({"재현됨", "이전 리뷰 유지"} & set(how)):
        p.add(f"{path}.how", "크리티컬·메이저는 「재현됨」(또는 재리뷰의 「이전 리뷰 유지」)이 필요하다. 재현하지 못했으면 관찰로 내린다")
    if "결정으로 내림" in how and not out["decided_source"]:
        p.add(f"{path}.decided_source", "「결정으로 내림」 은 출처(코멘트 ID 또는 결정 날짜와 결정자 역할)가 필요하다")
    if out["decided_source"] and "결정으로 내림" not in how:
        p.add(f"{path}.decided_source", "how 에 「결정으로 내림」 이 있을 때만 쓴다")

    cmp_ = out["compare_html"]
    if cmp_ is not None:
        if not isinstance(cmp_, str) or '<div class="compare">' not in cmp_:
            p.add(f"{path}.compare_html", "dupcheck.py --html 출력 원문이어야 한다(<div class=\"compare\"> 로 시작)")
        elif "<!--" in cmp_:
            p.add(f"{path}.compare_html", "HTML 주석(<!--)이 있다")
        if isinstance(cmp_, str):
            for bad in markup_problems(cmp_, COMPARE_TAGS, svg=False):
                p.add(f"{path}.compare_html", bad)
        if kind not in ("dup", "reuse"):
            p.add(f"{path}.compare_html", "중복·미재사용 항목에만 쓴다")
    if kind == "dup" and not cmp_:
        p.add(f"{path}.compare_html", "중복 항목은 dupcheck.py --html 출력이 필요하다(코드 두 조각 + 유사도)")

    fig = it.get("figure")
    if fig is not None:
        fp = f"{path}.figure"
        if not isinstance(fig, dict):
            p.add(fp, "{\"svg\": ..., \"caption\": ...} 이어야 한다")
        else:
            out["figure"] = {"svg": need_svg(p, fig.get("svg"), f"{fp}.svg"), "caption": need_str(p, fig, "caption", fp)}

    if kind == "observation":
        if not out["evidence"] and not out["rows"]:
            p.add(f"{path}.evidence", "관찰은 판단(왜 결함으로 세지 않는지)이 필요하다")
        for k in ("cause", "question", "inline", "regression_of"):
            if it.get(k) not in (None, ""):
                p.add(f"{path}.{k}", "관찰 항목에는 쓰지 않는다")
        has_dec = it.get("decision") is not None
        if out["proposal"] and not has_dec:
            p.add(f"{path}.decision", "제안에는 결정 기록 6항이 붙어야 한다")
        if has_dec and not out["proposal"]:
            p.add(f"{path}.proposal", "decision 이 있으면 proposal 도 필요하다")
        if has_dec:
            out["decision"] = decision_check(p, it.get("decision"), f"{path}.decision")
        return out

    if not out["evidence"] and not cmp_:
        p.add(f"{path}.evidence", "증거(재현·대조·변이 결과)가 필요하다")

    # 제안 · 결정 기록
    has_dec = it.get("decision") is not None
    if out["cause"] and out["question"]:
        p.add(path, "cause 와 question 을 같이 쓰지 않는다")
    if out["cause"]:
        if out["proposal"] or has_dec:
            p.add(f"{path}.proposal", "구조 원인에 속한 항목의 제안은 원인 칸에 있다. proposal 과 decision 을 쓰지 않는다")
    elif out["question"]:
        if has_dec and not out["proposal"]:
            p.add(f"{path}.decision", "proposal 없이 decision 만 있다")
    if not out["cause"]:
        if out["proposal"] and not has_dec:
            p.add(f"{path}.decision", "제안에는 결정 기록 6항이 붙어야 한다(결정 기록이 없는 제안은 적지 않는다)")
        if has_dec and not out["proposal"]:
            p.add(f"{path}.proposal", "decision 이 있으면 proposal 도 필요하다")
    if has_dec and not out["cause"]:
        out["decision"] = decision_check(p, it.get("decision"), f"{path}.decision")

    ro = out["regression_of"]
    if ro is not None:
        if r.get("rereview") is None:
            p.add(f"{path}.regression_of", "회귀 사슬은 rereview 가 있을 때만 쓴다")
        if not isinstance(ro, dict):
            p.add(f"{path}.regression_of", "{\"prev\": 이전 항목 ID, \"commit\": sha} 이어야 한다")
            out["regression_of"] = None
        else:
            out["regression_of"] = {"prev": need_str(p, ro, "prev", f"{path}.regression_of"), "commit": need_str(p, ro, "commit", f"{path}.regression_of")}

    # 인라인
    inl = it.get("inline")
    kept = "이전 리뷰 유지" in how
    if kind in ("critical", "major"):
        if kept:
            if inl is not None:
                p.add(f"{path}.inline", "이전 리뷰 유지 항목의 인라인은 이미 게시돼 있다. 새 인라인을 쓰지 않는다")
            out["inline"] = None
        else:
            if not isinstance(inl, dict):
                p.add(f"{path}.inline", "크리티컬·메이저는 {\"path\", \"line\"} 인라인 위치가 필요하다")
                out["inline"] = None
            else:
                ln = need_int(p, inl, "line", f"{path}.inline")
                o = {"path": need_str(p, inl, "path", f"{path}.inline"), "line": ln}
                if "start_line" in inl:
                    o["start_line"] = need_int(p, inl, "start_line", f"{path}.inline")
                    if o["start_line"] >= ln:
                        p.add(f"{path}.inline.start_line", "line 보다 작아야 한다")
                out["inline"] = o
    elif inl is not None:
        p.add(f"{path}.inline", "인라인 코멘트는 크리티컬·메이저에만 단다")
        out["inline"] = None
    return out


def _cross(p: Problems, r: dict) -> None:
    ids: Counter = Counter()
    for x in r["items"]:
        ids[x["id"]] += 1
    for x in r["causes"]:
        ids[x["id"]] += 1
    for x in r["questions"]:
        ids[x["id"]] += 1
    for k, n in ids.items():
        if n > 1 and k:
            p.add("$", f"ID {k} 가 {n}번 나온다")
    item_ids = {x["id"] for x in r["items"]}
    kinds = {x["id"]: x["kind"] for x in r["items"]}
    cause_ids = {c["id"] for c in r["causes"]}
    q_ids = {q["id"] for q in r["questions"]}

    for m in r["intent"]["mismatches"]:
        if m["item"] and m["item"] not in item_ids:
            p.add("$.intent.mismatches", f"item {m['item']} 가 items 에 없다")
    for x in r["items"]:
        if x["cause"] and x["cause"] not in cause_ids:
            p.add(f"item {x['id']}.cause", f"없는 원인 {x['cause']}")
        if x["question"] and x["question"] not in q_ids:
            p.add(f"item {x['id']}.question", f"없는 결정 필요 {x['question']}")
    for c in r["causes"]:
        members = [x for x in r["items"] if x["cause"] == c["id"]]
        if len(members) < 2:
            p.add(f"cause {c['id']}", f"원인은 확인된 결함 2건 이상이 cause 로 가리켜야 선다(규칙 6). 지금 {len(members)}건")
    for q in r["questions"]:
        for o in q["options"]:
            for ref in o["remaining"]:
                if ref not in item_ids:
                    p.add(f"question {q['id']}", f"선택지 {o['name']} 의 remaining 에 없는 항목 {ref}")
    for row in r["candidates"]["rows"]:
        ref = row["ref"]
        if ref:
            if ref not in item_ids:
                p.add("$.candidates", f"ref {ref} 가 items 에 없다")
            elif row["action"] == "관찰" and kinds[ref] != "observation":
                p.add("$.candidates", f"action=관찰 인데 {ref} 는 관찰 항목이 아니다")
            elif row["action"] == "반영" and kinds[ref] == "observation":
                p.add("$.candidates", f"action=반영 인데 {ref} 는 관찰 항목이다")
    for x in r["items"]:
        ro = x["regression_of"]
        if ro and r["rereview"] and ro["prev"] not in {row["id"] for row in r["rereview"]["previous"]}:
            p.add(f"item {x['id']}.regression_of", f"prev {ro['prev']} 가 rereview.previous 에 없다")
    if r["rereview"]:
        carried = {x["id"] for x in r["items"] if "이전 리뷰 유지" in x["how"]} | cause_ids
        for row in r["rereview"]["previous"]:
            if row["status"] == "잔존" and row["id"] not in carried:
                p.add("$.rereview.previous", f"{row['id']} 는 잔존인데 같은 ID 의 「이전 리뷰 유지」 항목이 items 에 없다(구조 원인은 causes)")

    r["verdict"] = verdict_of(r)
    if r["rereview"] is None and any(h == "이전 리뷰 유지" for x in r["items"] for h in x["how"]):
        p.add("$", "이전 리뷰 유지 항목이 있는데 rereview 가 없다")


# ---------------------------------------------------------------- 문자열 도구

def esc(s: str) -> str:
    return html.escape(s, quote=False)


def t(s: str) -> str:
    """텍스트 칸 → HTML. 백틱 구간만 <code> 로 바꾼다."""
    return re.sub(r"`([^`]+)`", lambda m: f"<code>{m.group(1)}</code>", esc(s))


def sent(s: str) -> str:
    s = s.strip()
    return s if s.endswith((".", "!", "?")) else s + "."


def md_cell(s: str) -> str:
    return s.replace("|", "\\|").replace("\n", " ")


def kind_label(x: dict) -> str:
    return KINDS[x["kind"]][0]


def evidence_label(x: dict) -> str:
    if x["evidence_label"]:
        return x["evidence_label"]
    k = x["kind"]
    if k in ("critical", "major"):
        return "재현"
    if k == "observation":
        return "판단"
    if k in ("dup", "reuse"):
        return "증거"
    if "재현됨" in x["how"]:
        return "재현"
    if "변이 실행" in x["how"]:
        return "변이"
    return "대조"


def proposal_text(x: dict) -> str:
    """항목의 제안 칸 문장. 없으면 빈 문자열."""
    if x["cause"]:
        return f"{x['cause']} 참조"
    if x["question"]:
        return f"{x['question']} 결정 뒤" + (f". {x['proposal']}" if x["proposal"] else "")
    return x["proposal"]


def how_text(x: dict) -> str:
    parts = list(x["how"])
    if x["decided_source"]:
        parts.append(f"출처: {x['decided_source']}")
    return " · ".join(parts)


def tests_total(r: dict) -> tuple[int, int]:
    return sum(x["passed"] for x in r["ver"]["repro_tests"]), sum(x["total"] for x in r["ver"]["repro_tests"])


def counts(r: dict) -> dict:
    c = Counter(x["kind"] for x in r["items"])
    return {
        "q": len(r["questions"]), "cause": len(r["causes"]), "critical": c["critical"], "major": c["major"],
        "dup": c["dup"], "reuse": c["reuse"], "arch": c["arch"], "minor": c["minor"], "obs": c["observation"],
    }


def short(sha: str, n: int = 9) -> str:
    return sha[:n]


def safety_proven(r: dict) -> bool:
    return r["ver"]["safety"]["ladder"] >= 4


def tier_text(r: dict) -> str:
    risk, hits = r["risk"], r["human_paths"]
    parts = [f"{r['tier']}(사람 승인 {APPROVALS[r['tier']]}명).", sent(risk["basis"])]
    for x in risk["high"]:
        parts.append(f"높음 사유({x['reason']}): {sent(x['text'])} {x['where']}.")
    if hits:
        shown = " · ".join(f"{label} `{path}`" for label, path in hits[:5])
        parts.append(f"항상 사람이 보는 경로 {len(hits)}개: {shown}" + (f" 외 {len(hits) - 5}개." if len(hits) > 5 else "."))
    if risk["person_reason"]:
        parts.append(f"사람 확인 사유: {sent(risk['person_reason'])}")
    parts.append(f"되돌리는 방법: {sent(risk['revert'])}")
    return " ".join(parts)


def auto_merge_text(r: dict) -> str:
    if r["blockers"]:
        state = "불가. 충족하지 못한 조건: " + " · ".join(r["blockers"]) + "."
    else:
        state = f"가능(커밋 {short(r['head'])} 기준)."
    return state + f" CI 는 {r['ci_read_at']} 에 읽었다. 이 줄은 표시다. 리뷰는 PR 을 승인하거나 머지하지 않는다."


def round_text(r: dict) -> str:
    """재리뷰의 회차 줄. 회차 상한에 이르렀는데 항목이 남아 있으면 접근을 다시 보라고 적는다."""
    n = review_round(r)
    if n >= ROUND_LIMIT and open_count(r):
        return f"{n}회째 리뷰인데 항목이 {open_count(r)}건 남아 있다. 수정을 더하기 전에 접근을 다시 본다."
    return f"{n}회째 리뷰."


def record_line(r: dict) -> str:
    """요약 리뷰 본문 끝의 기록 주석. review-stats.py 가 머지된 PR 에서 읽는다."""
    record = {"head": r["head"], "verdict": r["verdict"], "tier": r["tier"], "auto_merge": not r["blockers"],
              "blockers": r["blockers"], "round": review_round(r)}
    return f"<!-- {RECORD_MARK} {json.dumps(record, ensure_ascii=False)} -->"


def mismatch_text(m: dict) -> str:
    return f"{m['side']}: {sent(m['text'])}" + (f" ({m['item']})" if m["item"] else "")


# ---------------------------------------------------------------- HTML

def chip_html(x: dict) -> str:
    out = [f'<span class="chip {KINDS[x["kind"]][1]}">{kind_label(x)}</span>']
    for h in x["how"]:
        cls = {"이전 리뷰 유지": "kept", "결정으로 내림": "decided"}.get(h, "how")
        out.append(f'<span class="chip {cls}">{h}</span>')
    if x["decided_source"]:
        out.append(f'<span class="sub">출처: {t(x["decided_source"])}</span>')
    out.append(f'<span class="chip">{esc(x["id"])}</span>')
    if x["chip_note"]:
        out.append(f'<span class="sub">{t(x["chip_note"])}</span>')
    return "".join(out)


def row(k: str, v: str, indent: str = "      ") -> str:
    return f'{indent}<div class="row"><span class="k">{k}</span><span class="v">{v}</span></div>'


def why_html(d: dict, indent: str = "      ") -> str:
    alts = []
    for a in d["alternatives"]:
        alts.append(f'<li><span class="{"pick" if a["pick"] else "drop"}">{"채택" if a["pick"] else "기각"}</span> {t(a["text"])}</li>')
    if d["single_reason"]:
        alts.append(f"<li>{t(d['single_reason'])}</li>")
    f = d["fitness"]
    fit = (f'<li><b>(a) 존재</b> {t(f["exists"])}</li><li><b>(b) 계층</b> {t(f["layer"])}</li>'
           f'<li><b>(c) 해소</b> {t(f["resolves"])}</li>')
    ind = indent + "  "
    return "\n".join([
        f'{indent}<details class="why"><summary>제안 근거</summary>',
        row("구간", t(d["segment"]), ind),
        row("대안", f"<ul>{''.join(alts)}</ul>", ind),
        row("근거", t(d["basis"]), ind),
        row("적합성", f"<ul>{fit}</ul>", ind),
        row("비용", t(d["cost"]), ind),
        row("강제 수준", t(d["enforcement"]), ind),
        f"{indent}</details>",
    ])


def item_html(x: dict, r: dict) -> str:
    L = ['    <article class="item">', f'      <div class="chips">{chip_html(x)}</div>', f"      <h3>{t(x['title'])}</h3>",
         row("where", " · ".join(t(w) for w in x["where"]))]
    if x["compare_html"]:
        ev = f'\n{x["compare_html"].strip()}\n'
        if x["evidence"]:
            ev += f"<p>{t(x['evidence'])}</p>"
        L.append(row(evidence_label(x), ev))
    elif x["evidence"]:
        L.append(row(evidence_label(x), t(x["evidence"])))
    for xr in x["rows"]:
        L.append(row(esc(xr["label"]), t(xr["text"])))
    if x["figure"]:
        L += ["      <figure>", f"        {x['figure']['svg']}", f"        <figcaption>{t(x['figure']['caption'])}</figcaption>", "      </figure>"]
    pt = proposal_text(x)
    if pt:
        L.append(row("제안", t(pt)))
    if x["decision"]:
        L.append(why_html(x["decision"]))
    L.append("    </article>")
    return "\n".join(L)


def items_block(items: list[dict], r: dict) -> str:
    return '  <div class="items">\n' + "\n".join(item_html(x, r) for x in items) + "\n  </div>"


def table(head: list[str], rows: list[list[str]]) -> str:
    th = "".join(f"<th>{h}</th>" for h in head)
    body = "\n".join("      <tr>" + "".join(cells) + "</tr>" for cells in rows)
    return f'  <div class="tablewrap"><table>\n    <thead><tr>{th}</tr></thead>\n    <tbody>\n{body}\n    </tbody>\n  </table></div>'


def q_html(q: dict, r: dict) -> str:
    rows = []
    for o in q["options"]:
        name = esc(o["name"]) + (" · 현재" if o["current"] else "")
        rem = " · ".join(esc(x) for x in o["remaining"]) or "없음"
        rows.append([f"<td>{name}</td>", f"<td>{t(o['gains'])}</td>", f"<td>{t(o['loses'])}</td>", f"<td>{rem}</td>"])
    bound = [x["id"] for x in r["items"] if x["question"] == q["id"]]
    return "\n".join([
        '    <article class="item">',
        f'      <div class="chips"><span class="chip cause">결정 필요</span><span class="chip">{esc(q["id"])}</span><span class="sub">결정자: {q["decider"]}</span></div>',
        f"      <h3>{t(q['question'])}</h3>",
        table(["선택지", "얻는 것", "잃는 것", "남는 항목"], rows),
        row("묶인 항목", " · ".join(esc(b) for b in bound) or "없음"),
        *([row("이전 회귀 사슬", f"이전 리뷰까지 {q['prior_chains']}건")] if q["prior_chains"] else []),
        row("의견", t(q["opinion"])),
        "    </article>",
    ])


def cause_html(c: dict, r: dict) -> str:
    members = [x for x in r["items"] if x["cause"] == c["id"]]
    defects = " · ".join(f"{esc(x['id'])}({esc(' · '.join(x['how']))})" for x in members)
    chips = f'<span class="chip cause">구조 원인</span>' + "".join(f'<span class="chip how">{h}</span>' for h in c["how"]) + f'<span class="chip">{esc(c["id"])}</span>'
    root, sym = c["root"], c["symptom"]
    scope = "PR 범위 안" if root["in_scope"] else "PR 범위 밖"
    L = [
        '    <article class="item">', f'      <div class="chips">{chips}</div>', f"      <h3>{t(c['title'])}</h3>",
        row("결함", defects), row("규칙", t(c["rule"])), row("대안 자리", t(c["alt_site"])),
        '      <div class="two">', "        <div>", "          <h3>근본 수정</h3>",
        f"          <p>{t(root['text'])} ({scope})</p>", why_html(root["decision"], "          "), "        </div>",
        "        <div>", "          <h3>증상 패치</h3>", f"          <p>{t(sym['text'])}</p>",
    ]
    if sym["recommended"]:
        L.append(why_html(sym["decision"], "          "))
    L += ["        </div>", "      </div>", "    </article>"]
    return "\n".join(L)


def ok_td(e: dict) -> str:
    cls = ' class="ok"' if e["ok"] else ""
    return f"<td{cls}>{t(e['result'])}</td>"


def lint_class(result: str) -> str:
    m = re.search(r"(\d+)\s*broken", result)
    return "ok" if not m or int(m.group(1)) == 0 else "warn"


def section(h2: str, body: str) -> str:
    return f"<section>\n  <h2>{h2}</h2>\n{body}\n</section>"


def build_html(r: dict, template: str) -> str:
    c = counts(r)
    rr = r["rereview"]
    new7 = short(r["head"], 7)
    prev7 = short(rr["prev_head"], 7) if rr else ""
    cm = c["critical"] + c["major"]
    pt, pn = tests_total(r)
    tests_pass = sum(s["passed"] for s in r["ver"]["suites"])

    head = template[: template.index("<main>")]
    head = re.sub(r"<!--.*?-->", "", head, flags=re.S)
    page_title = esc("PR #%d %s 리뷰" % (r["pr"], r["title"]))
    head = re.sub(r"<title>.*?</title>", lambda m: f"<title>{page_title}</title>", head, count=1, flags=re.S)
    head = re.sub(r"\n{3,}", "\n\n", head)

    ch = r["change"]
    paren = f" ({esc(r['change_note'])})" if r["change_note"] else (f" (src {ch['src']} · tests {ch['tests']})" if "src" in ch else "")
    sub = (f'{esc(REPO)} · base <code>{esc(r["base_ref"])}</code> {esc(r["base_sha"])} · head {short(r["head"])} · 리뷰 {r["date"]} · '
           f'변경 {ch["files"]}파일 +{ch["additions"]} −{ch["deletions"]}{paren}')
    if rr:
        sub += f" · 재리뷰 {prev7} → {new7}"

    # 판정 상자
    cnt_line = (f"크리티컬·메이저 {cm}건, 마이너 {c['minor']}건, 중복 {c['dup']}건, 미재사용 {c['reuse']}건, 아키텍처 {c['arch']}건."
                + (f" {r['verdict_note']}" if r["verdict_note"] else ""))
    if rr:
        cnt_line = f"재리뷰: {prev7} → {new7}. " + cnt_line
    dec_line = ("없음." if not r["questions"] else
                " ".join(f"{q['id']} {sent(q['question'])}" for q in r["questions"]) + " 수정 전에 답이 먼저 필요하다.")
    dup_ids = [x["id"] for x in r["items"] if x["kind"] in ("dup", "reuse")]
    dup_line = ("없음." if not dup_ids else f"중복 {c['dup']}건 · 미재사용 {c['reuse']}건({' · '.join(dup_ids)}).") + (f" {r['dup_note']}" if r["dup_note"] else "")
    a = r["arch"]
    arch_line = f"`lint-imports` {a['lint_imports']}. `.importlinter` 변경: {a['importlinter_change']}. " + (f"발견 {c['arch']}건." if c["arch"] else "발견 없음.")
    if c["cause"]:
        out_scope = sum(1 for x in r["causes"] if not x["root"]["in_scope"])
        struct_line = (f"원인 {c['cause']}개({' · '.join(x['id'] for x in r['causes'])}). 근본 수정이 PR 범위를 넘는 원인 {out_scope}개.")
    else:
        struct_line = "원인 0개. 결함은 전부 국소다."
    sf = r["ver"]["safety"]
    if safety_proven(r):
        safety_line = f"{t(sf['fact'])} · 증명됨 {sf['ladder']}/5 (로그 <code>{esc(sf['log'])}</code>)"
    else:
        safety_line = f"{t(sf['fact'])} · 미증명(사다리 {sf['ladder']})"
    verdict = (
        f'<section class="verdict{VERDICTS[r["verdict"]]}" aria-label="판정">\n'
        f'  <p class="big">판정: {r["verdict"]}</p>\n  <p>{t(cnt_line)}</p>\n'
        f'  <p><strong>위험 등급</strong> {t(tier_text(r))}</p>\n  <p><strong>자동 머지</strong> {t(auto_merge_text(r))}</p>\n'
        + (f'  <p><strong>리뷰 회차</strong> {t(round_text(r))}</p>\n' if rr else "")
        + f'  <p><strong>결정 필요</strong> {t(dec_line)}</p>\n  <p><strong>중복·미재사용</strong> {t(dup_line)}</p>\n'
        f'  <p><strong>아키텍처</strong> {t(arch_line)}</p>\n  <p><strong>구조</strong> {t(struct_line)}</p>\n'
        f'  <p><strong>안전 사실</strong> {safety_line}</p>\n'
        f'  <p><strong>검증 방식</strong> 문제는 전부 PR head 에서 재현 테스트 또는 코드 대조로 확인했다.</p>\n</section>'
    )

    tile_vals = [
        (c["q"], ""), (c["cause"], ""), (c["critical"], ""), (c["major"], ""), (c["dup"] + c["reuse"], ""), (c["arch"], ""),
        (c["minor"], ""), (f"{pt}/{pn}" if pn else "0", " ok"), (tests_pass, " ok"),
    ]
    tiles = '<section class="tiles" aria-label="카운트">\n' + "\n".join(
        f'  <div class="tile"><span class="n{cls}">{v}</span><span class="l">{lab}</span></div>' for (v, cls), lab in zip(tile_vals, TILES)
    ) + "\n</section>"

    it = r["intent"]
    mismatch_list = "".join(f"    <li>{t(mismatch_text(m))}</li>\n" for m in it["mismatches"])
    match_line = f"불일치 {len(it['mismatches'])}건." if it["mismatches"] else "일치."
    intent = (
        '<section class="intent" aria-label="의도">\n'
        f'  <p><strong>변경 의도</strong> {t(sent(it["change"]))} <span class="sub">출처: {t(it["source"])}</span></p>\n'
        f'  <p><strong>구현 의도</strong> {t(sent(it["implementation"]))}</p>\n'
        f'  <p><strong>의도 대조</strong> {match_line}</p>\n'
        + (f"  <ul>\n{mismatch_list}  </ul>\n" if mismatch_list else "")
        + "</section>"
    )

    secs = []
    # 0 결정 필요
    chains = [(x["regression_of"], x) for x in r["items"] if x["regression_of"]]
    s0 = ""
    if chains:
        s0 += table(["이전 항목", "고친 커밋", "새 항목", "밑에 있는 결정"], [
                [f"<td>{esc(ro['prev'])}</td>", f"<td><code>{esc(ro['commit'])}</code></td>", f"<td>{esc(x['id'])}</td>", f"<td>{esc(x['question']) or '없음'}</td>"]
                for ro, x in chains]) + "\n"
    if not r["questions"]:
        s0 += "  <p>결정 필요로 올린 것은 없다.</p>" if chains else "  <p>없음.</p>"
    else:
        s0 += '  <div class="items">\n' + "\n".join(q_html(q, r) for q in r["questions"]) + "\n  </div>"
    secs.append(section(H2[0], s0))
    # 1 구조 진단
    fig = (f'  <figure>\n    {r["figure_svg"]}\n    <figcaption>{t(r["figure_caption"])}</figcaption>\n  </figure>')
    if r["causes"]:
        s1 = fig + '\n  <div class="items">\n' + "\n".join(cause_html(x, r) for x in r["causes"]) + "\n  </div>"
        if r["structure_note"]:
            s1 = f"  <p>{t(r['structure_note'])}</p>\n" + s1
    else:
        s1 = f"  <p>{t('원인 없음. 결함은 전부 국소다.' + (' ' + r['structure_note'] if r['structure_note'] else ''))}</p>\n" + fig
    secs.append(section(H2[1], s1))
    # 2, 3, 5, 6
    by = lambda *ks: [x for x in r["items"] if x["kind"] in ks]
    for h, ks in ((H2[2], ("critical", "major")), (H2[3], ("dup", "reuse"))):
        xs = by(*ks)
        secs.append(section(h, items_block(xs, r) if xs else "  <p>없음.</p>"))
    # 4 아키텍처
    rows4 = [
        ["<td><code>uv run lint-imports</code></td>", f'<td class="{lint_class(a["lint_imports"])}">{t(a["lint_imports"])}</td>'],
        ["<td><code>.importlinter</code> 변경 · <code>ignore_imports</code> 추가</td>", f"<td>{t(a['importlinter_change'])}</td>"],
        ["<td>judgment · agent_framework 어휘 유입</td>", f"<td>{t(a['vocabulary'])}</td>"],
        ["<td>새 포트 · 미들웨어 등록 순서</td>", f"<td>{t(a['ports'])}</td>"],
    ]
    for e in a["extra_rows"]:
        rows4.append([f"<td>{t(e['check'])}</td>", ok_td(e)])
    arch_items = by("arch")
    s4 = table(["검사", "결과"], rows4) + "\n"
    s4 += items_block(arch_items, r) if arch_items else '  <p class="sub" style="margin-top:8px">발견 없음.</p>'
    secs.append(section(H2[4], s4))
    xs = by("minor")
    secs.append(section(H2[5], items_block(xs, r) if xs else "  <p>없음.</p>"))
    xs = by("observation")
    secs.append(section(H2[6], items_block(xs, r) if xs else "  <p>없음.</p>"))
    # 7 재사용
    if r["reused"]:
        s7 = table(["자리", "무엇을 재사용했나"], [[f"<td><code>{esc(x['where'])}</code></td>", f"<td>{t(x['what'])}</td>"] for x in r["reused"]])
    else:
        s7 = "  <p>없음.</p>"
    secs.append(section(H2[7], s7))
    # 8 검증
    v = r["ver"]
    vr: list[list[str]] = []
    if v["ruff"]:
        vr.append(["<td><code>uv run ruff check src tests</code> · <code>ruff format --check</code></td>", f'<td class="ok">{t(v["ruff"])}</td>'])
    vr.append(["<td><code>uv run lint-imports</code></td>", f'<td class="{lint_class(a["lint_imports"])}">{t(a["lint_imports"])}</td>'])
    for s in v["suites"]:
        res = f"{s['passed']} passed" + (f" · {s['detail']}" if s["detail"] else "") + f". 로그 `{s['log']}`"
        vr.append([f"<td><code>{esc(s['command'])}</code></td>", f'<td class="ok">{t(res)}</td>'])
    for e in v["checks"]:
        vr.append([f"<td>{t(e['check'])}</td>", ok_td(e)])
    ef = v["existing_failures"]
    if ef["count"]:
        ef_txt = f"{ef['count']}건 · {ef['detail']}. 판정 수 제외"
    else:
        ef_txt = "없음" + (f". {ef['detail']}" if ef["detail"] else "")
    vr.append(["<td>기존 실패(base 동일)</td>", f"<td>{t(ef_txt)}</td>"])
    if safety_proven(r):
        sf_txt = f"{sf['fact']} · 확신 {sf['ladder']}/5" + (f" · {sf['evidence']}" if sf["evidence"] else "") + f" · 로그 `{sf['log']}`"
    else:
        sf_txt = f"미증명(사다리 {sf['ladder']}, {sf['stopped_at']}): {sf['fact']}"
    vr.append(["<td>안전 사실</td>", f"<td>{t(sf_txt)}</td>"])
    rk = "<br>".join(t(f"{x['risk']} · {x['how']} · 확신 {x['ladder']}/5") for x in v["resolved_risks"]) or "없음"
    vr.append(["<td>확인하고 해소한 위험</td>", f"<td>{rk}</td>"])
    m = v["mutation"]
    if m:
        mt = (f"변이 {m['checked']}개 · 변이에도 통과 {m['survived']}개" + (f"({m['detail']})" if m["detail"] else "")
              + f" · 테스트가 잡은 변이 {m['checked'] - m['survived']}개 · 로그 `{m['log']}`")
    else:
        mt = "없음"
    vr.append(["<td>PR 테스트 변이 실행</td>", f"<td>{t(mt)}</td>"])
    N = r["pr"]
    lbl = f"<td>리뷰 재현 테스트 <code>test_zz_pr{N}_review_repro*.py</code> · <code>zz_pr{N}_review_repro*.test.tsx</code></td>"
    if v["repro_tests"]:
        lines = []
        for x in v["repro_tests"]:
            cnt = f"{x['passed']} passed" if x["passed"] == x["total"] else f"{x['passed']}/{x['total']} passed"
            lines.append(t(f"`{x['file']}` {cnt}" + (f"({x['covers']})" if x["covers"] else "") + f" · `{x['log']}`"))
        vr.append([lbl, '<td class="ok">' + "<br>".join(lines) + "</td>"])
    else:
        vr.append([lbl, "<td>없음</td>"])
    vr.append(["<td>CodeRabbit · 사람 리뷰</td>", f"<td>{t(v['reviews_seen'])}</td>"])
    s8 = table(["항목", "결과"], vr)
    s8 += '\n  <h3 class="t">후보 처리표</h3>\n'
    if r["candidates"]["note"]:
        s8 += f'  <p class="sub">{t(r["candidates"]["note"])}</p>\n'
    cr = []
    for x in r["candidates"]["rows"]:
        disp = {"반영": f"반영 → {x['ref']}", "관찰": f"관찰 → {x['ref']}", "기각": f"기각 — {x['reason']}"}[x["action"]]
        if x["action"] != "기각" and x["reason"]:
            disp += f" ({x['reason']})"
        cr.append([f"<td>{t(x['source'])}</td>", f"<td>{t(x['candidate'])}</td>", f"<td>{t(disp)}</td>"])
    if not cr:
        cr = [["<td>없음</td>", "<td>후보 없음</td>", "<td>—</td>"]]
    s8 += table(["출처", "후보", "처리"], cr)
    if rr:
        s8 += '\n  <h3 class="t">이전 항목 상태 (재리뷰)</h3>\n'
        s8 += table(["ID", "이전 분류", "새 head 상태", "확인 방법"], [
            [f"<td>{t(x['id'])}</td>", f"<td>{x['prev_class']}</td>",
             f"<td>{x['status']}{t(' — ' + x['status_note']) if x['status_note'] else ''}</td>", f"<td>{t(x['how'])}</td>"]
            for x in rr["previous"]])
    if r["pr_body_correction"]:
        s8 += f'\n  <p class="sub" style="margin-top:10px">{t(r["pr_body_correction"])}</p>'
    secs.append(section(H2[8], s8))

    header = f'<header>\n  <h1>{page_title}</h1>\n  <p class="sub">{sub}</p>\n</header>'
    return head + "<main>\n" + "\n\n".join([header, verdict, tiles, intent] + secs) + "\n</main>\n</body>\n</html>\n"


def check_template(template: str) -> list[str]:
    """템플릿이 이 스크립트가 아는 모양인지 본다. 어긋나면 스크립트를 고쳐야 한다."""
    out = []
    h2 = re.findall(r"<h2>(.*?)</h2>", template, flags=re.S)
    if h2 != H2:
        out.append(f"report-template.html 의 절 제목이 렌더러와 다르다.\n  템플릿: {h2}\n  렌더러: {H2}")
    tiles = re.findall(r'<span class="l">(.*?)</span>', template)
    if tiles != TILES:
        out.append(f"report-template.html 의 카운트 타일이 렌더러와 다르다.\n  템플릿: {tiles}\n  렌더러: {TILES}")
    if "<main>" not in template:
        out.append("report-template.html 에 <main> 이 없다")
    return out


# ---------------------------------------------------------------- Markdown · JSON

def body_md(r: dict, url: str) -> str:
    c = counts(r)
    rr = r["rereview"]
    new7 = short(r["head"], 7)
    L = []
    title = f"## 리뷰 요약 — {r['verdict']}"
    if rr:
        title += f" (재리뷰 {short(rr['prev_head'], 7)} → {new7})"
    L += [title, ""]
    if url:
        L += ["> [!IMPORTANT]", f"> ### 전체 리뷰 보고서: {url}", "> 링크가 있는 누구나 열 수 있습니다. 같은 링크를 마지막 코멘트에도 두었습니다.", ""]
    cm = c["critical"] + c["major"]
    L += [f"**판정: {r['verdict']}.** 크리티컬·메이저 {cm}건, 마이너 {c['minor']}건, 중복 {c['dup']}건, 미재사용 {c['reuse']}건, 아키텍처 {c['arch']}건. 구조 원인 {c['cause']}."
          + (f" {r['verdict_note']}" if r["verdict_note"] else ""), ""]
    it = r["intent"]
    L += [f"**위험 등급.** {tier_text(r)}", "", f"**자동 머지.** {auto_merge_text(r)}", "",
          f"**변경 의도.** {sent(it['change'])} 출처: {sent(it['source'])}", "", f"**구현 의도.** {sent(it['implementation'])}", ""]
    if it["mismatches"]:
        L += [f"**의도 대조.** 불일치 {len(it['mismatches'])}건."] + [f"- {mismatch_text(m)}" for m in it["mismatches"]] + [""]
    else:
        L += ["**의도 대조.** 일치.", ""]
    if rr:
        def line(rows):
            n: Counter = Counter()
            for x in rows:
                n[x["status"]] += x["count"]
            return f"해소 {n['해소']} · 잔존 {n['잔존']} · 결정으로 내림 {n['결정으로 내림']}"
        main = [x for x in rr["previous"] if x["prev_class"] != "관찰"]
        obs = [x for x in rr["previous"] if x["prev_class"] == "관찰"]
        s = f"이전 {sum(x['count'] for x in main)}건: {line(main)}"
        if obs:
            s += f". 이전 관찰 {sum(x['count'] for x in obs)}건: {line(obs)}"
        L += [s + ".", "", f"**리뷰 회차.** {round_text(r)}", ""]
    if r["questions"]:
        L += ["### 먼저 정할 것", ""]
        for q in r["questions"]:
            L += [f"**{q['id']}.** {q['question']}", "", "| 선택지 | 얻는 것 | 잃는 것 | 남는 항목 |", "|---|---|---|---|"]
            for o in q["options"]:
                name = o["name"] + (" · 현재" if o["current"] else "")
                L.append(f"| {md_cell(name)} | {md_cell(o['gains'])} | {md_cell(o['loses'])} | {md_cell(' · '.join(o['remaining']) or '없음')} |")
            L += ["", f"결정자: {q['decider']}. 수정 전에 답을 먼저 달아 주세요.", ""]
            if q["prior_chains"]:
                L += [f"이전 리뷰까지 이 질문에 묶인 회귀 사슬: {q['prior_chains']}건.", ""]
            for x in r["items"]:
                if x["regression_of"] and x["question"] == q["id"]:
                    ro = x["regression_of"]
                    L += [f"회귀 사슬: {ro['prev']} → {ro['commit']} → {x['id']}.", ""]
    loose = [x for x in r["items"] if x["regression_of"] and not x["question"]]
    for x in loose:
        ro = x["regression_of"]
        L.append(f"회귀 사슬: {ro['prev']} → {ro['commit']} → {x['id']}. 결정 필요로 올리지 않았습니다.")
    if loose:
        L.append("")
    rows = [x for x in r["items"] if x["kind"] != "observation"]
    if rows:
        L += ["| 항목 | 내용 | 확인 방법 |", "|---|---|---|"]
        for x in rows:
            parts = [sent(x["title"])]
            if x["evidence"]:
                parts.append(sent(x["evidence"]))
            pt = proposal_text(x)
            if pt:
                parts.append("제안: " + sent(pt))
            L.append(f"| {kind_label(x)} {x['id']} | {md_cell(' '.join(parts))} | {md_cell(how_text(x))} |")
        L.append("")
    else:
        L += ["크리티컬·메이저·마이너·중복·미재사용·아키텍처 항목이 없습니다.", ""]
    if r["causes"]:
        for cz in r["causes"]:
            defects = " · ".join(x["id"] for x in r["items"] if x["cause"] == cz["id"])
            ask = "근본 수정이 PR 범위 밖입니다. 후속 Story 와 이 PR 의 증상 패치 중 어느 쪽인지 PR 본문에 적어 주세요."
            if cz["root"]["in_scope"]:
                ask = "근본 수정이 PR 범위 안입니다."
            sym = f"증상 패치: {sent(cz['symptom']['text'])}" if cz["symptom"]["recommended"] else f"증상 패치는 권하지 않습니다. {sent(cz['symptom']['text'])}"
            L += [f"**구조 진단 {cz['id']}.** {sent(cz['title'])} 설명하는 결함: {defects}. 근본 수정: {sent(cz['root']['text'])} {sym} {ask}", ""]
    else:
        L += ["구조 진단: 원인 없음. 결함은 전부 국소입니다.", ""]
    if r["pr_body_correction"]:
        L += [f"PR 본문 정정 요청: {r['pr_body_correction']}", ""]
    L += [verify_line(r), "", record_line(r), ""]
    return "\n".join(L).rstrip() + "\n"


def verify_line(r: dict) -> str:
    v = r["ver"]
    pt, pn = tests_total(r)
    sf = v["safety"]
    parts = [f"재현 {pt}/{pn}" if pn else "재현 없음"]
    parts.append(f"안전 사실({sf['fact']}) 증명됨 {sf['ladder']}/5" if safety_proven(r) else f"안전 사실({sf['fact']}) 미증명(사다리 {sf['ladder']})")
    if v["mutation"]:
        parts.append(f"PR 테스트 변이 실행(변이 {v['mutation']['checked']} · 변이에도 통과 {v['mutation']['survived']})")
    parts.append(f"lint-imports {r['arch']['lint_imports']}")
    parts += [f"{s['label']} {s['passed']} passed" for s in v["suites"]]
    parts.append(f"기존 실패 {v['existing_failures']['count']}건(base 동일)")
    return "**검증.** " + " · ".join(parts) + "."


def inline_comments(r: dict) -> list[dict]:
    out = []
    for x in r["items"]:
        if not x["inline"]:
            continue
        b = f"**{kind_label(x)} {x['id']}.** {x['title']}\n\n{evidence_label(x)}: {x['evidence']}"
        pt = proposal_text(x)
        if pt:
            b += f"\n\n제안: {pt}"
        c = {"path": x["inline"]["path"], "line": x["inline"]["line"], "side": "RIGHT", "body": b}
        if "start_line" in x["inline"]:
            c = {"path": c["path"], "start_line": x["inline"]["start_line"], "line": c["line"], "side": "RIGHT", "body": b}
        out.append(c)
    return out


def link_md(r: dict, url: str, n_inline: int) -> str:
    c = counts(r)
    pt, pn = tests_total(r)
    sf = r["ver"]["safety"]
    rr = r["rereview"]
    bits = [f"구조 원인 {c['cause']}", f"크리티컬 {c['critical']}", f"메이저 {c['major']}", f"마이너 {c['minor']}"]
    bits.append(f"재현 테스트 {pt}/{pn}" if pn else "재현 테스트 없음")
    bits.append(f"안전 사실 증명됨 {sf['ladder']}/5" if safety_proven(r) else f"안전 사실 미증명(사다리 {sf['ladder']})")
    bits.append(f"lint-imports {r['arch']['lint_imports']}")
    where = "요약과 인라인 코멘트는 위 리뷰에 있습니다." if (n_inline or rr) else "요약은 위 리뷰에 있습니다."
    lead = f"담긴 것({'재리뷰, ' if rr else ''}head {short(r['head'])})" if rr else "담긴 것"
    return "\n".join([
        f"## PR #{r['pr']} 전체 리뷰 보고서", "", f"### {url}", "", "> [!IMPORTANT]", "> **링크가 있는 누구나 열 수 있습니다.**",
        f"> {lead} — {' · '.join(bits)} · 항목별 제안. {where}", "",
    ])


def comments_md(r: dict, body: str, inline: list[dict], link: str) -> str:
    N, rr = r["pr"], r["rereview"]
    L = []
    if rr:
        L += [f"# PR #{N} 코멘트 초안 (재리뷰 {short(rr['prev_head'], 7)} → {short(r['head'], 7)}, 게시 전, head {short(r['head'])})", "",
              "재리뷰 게시 절차(`reference/publish.md` 「재리뷰 게시」): 이전 리뷰 본문 PUT → 해소된 인라인 DELETE → 새 인라인 리뷰 POST → 링크 코멘트 PATCH. id 는 `prN-published.json` 에서 읽는다.".replace("prN", f"pr{N}"), "",
              f"## 1) 요약 리뷰 본문 PUT (`gh api -X PUT repos/{REPO}/pulls/{N}/reviews/<review_id> --input pr{N}-review-body.json`)", "", body.rstrip(), ""]
        n = 2
        if rr["resolved_inline"]:
            L += [f"## {n}) 해소된 인라인 DELETE (`gh api -X DELETE repos/{REPO}/pulls/comments/<id>`)", ""]
            L += [f"- {x['id']} — {x['note']}" for x in rr["resolved_inline"]] + [""]
            n += 1
        L += [f"## {n}) 새 인라인 리뷰 POST (`gh api -X POST repos/{REPO}/pulls/{N}/reviews --input pr{N}-review.json`, body \"재리뷰 인라인 — 요약은 위 리뷰\", 인라인 {len(inline)}건)", ""]
        if not inline:
            L += ["새 인라인이 없다. POST 하지 않는다.", ""]
        n += 1
    else:
        L += [f"# PR #{N} 코멘트 초안 (게시 전)", "", f"## 1. 요약 리뷰 (event: COMMENT, 인라인 {len(inline)}건)", "", body.rstrip(), ""]
        n = 2
        if inline:
            L += [f"## 2. 인라인 코멘트 {len(inline)}건", ""]
            n = 3
    for c in inline:
        loc = f"{c['path']}:{c['start_line']}-{c['line']}" if "start_line" in c else f"{c['path']}:{c['line']}"
        L += [f"### {loc}", "", c["body"], ""]
    if link:
        verb = f"{n}) 링크 전용 코멘트 PATCH (`gh api -X PATCH repos/{REPO}/issues/comments/<link_comment_id> -F body=@pr{N}-link-comment.md`)" if rr else f"{n}. 링크 전용 마지막 코멘트"
        L += [f"## {verb}", "", link.rstrip(), ""]
    return "\n".join(L).rstrip() + "\n"


def load_script(name: str):
    path = Path(__file__).resolve().parent / name
    if not path.exists():
        return None
    spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- main

def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("items", help="항목 JSON 경로")
    ap.add_argument("outdir", help="출력 디렉터리")
    ap.add_argument("artifact_url", nargs="?", default="", help="Artifact URL. 있으면 링크 박스와 링크 전용 코멘트를 만든다")
    args = ap.parse_args(argv)

    problems = Problems()
    try:
        raw = json.loads(Path(args.items).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"오류: {args.items} 를 읽지 못했다: {e}", file=sys.stderr)
        return 1
    template = TEMPLATE.read_text(encoding="utf-8")
    for m in check_template(template):
        problems.add("report-template.html", m)
    r = normalize(raw, problems)
    if r.get("pr"):
        measure(r, Path(args.outdir), problems)
    global REPO
    REPO = r.get("repo") or ""
    url = args.artifact_url.strip()
    if url and not re.match(r"^https://\S+$", url):
        problems.add("artifact_url", "https:// 로 시작하는 URL 이어야 한다")
    if problems.items:
        print(f"입력 오류 {len(problems.items)}건. 파일을 쓰지 않았다.", file=sys.stderr)
        for line in problems.items:
            print(f"  - {line}", file=sys.stderr)
        return 1

    page = build_html(r, template)
    body = body_md(r, url)
    inline = inline_comments(r)
    N = r["pr"]
    link = link_md(r, url, len(inline)) if url else ""
    review = {"commit_id": r["head"], "event": "COMMENT", "body": "재리뷰 인라인 — 요약은 위 리뷰" if r["rereview"] else body.rstrip() + "\n", "comments": inline}

    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)
    files = {
        f"pr{N}-review.html": page,
        f"pr{N}-comments.md": comments_md(r, body, inline, link),
        f"pr{N}-review.json": json.dumps(review, ensure_ascii=False, indent=2),
    }
    if r["rereview"]:
        files[f"pr{N}-review-body.json"] = json.dumps({"body": body.rstrip() + "\n"}, ensure_ascii=False, indent=2)
    if link:
        files[f"pr{N}-link-comment.md"] = link

    cr = load_script("check-report.py")
    if cr is not None:
        tmp = out / f".pr{N}-review.html.tmp"
        tmp.write_text(page, encoding="utf-8")
        try:
            bad = cr.check_html(tmp)
        finally:
            tmp.unlink(missing_ok=True)
        if bad:
            print("생성한 HTML 이 check-report.py 의 자리표시자 검사에 걸렸다. 파일을 쓰지 않았다.", file=sys.stderr)
            for b in bad:
                print(f"  - {b.replace(tmp.name, f'pr{N}-review.html')}", file=sys.stderr)
            return 1

    for name, text in files.items():
        (out / name).write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
        print(f"쓴 파일: {out / name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
