# 항목 JSON 형식: `scripts/render-report.py` 의 입력

SKILL.md 의 용어를 그대로 쓴다. 리뷰어는 이 JSON 파일 하나에 항목을 적는다. 스크립트가 보고서 HTML, 코멘트 초안, `gh api` 입력, 링크 코멘트를 이 JSON 에서 만든다. 같은 사실은 한 칸에만 적는다. 개수, 판정 상자의 줄, 요약 리뷰 표, 인라인 본문은 스크립트가 항목에서 계산한다.

```bash
SK=<이 스킬의 base 디렉터리>; S="${PR_REVIEW_DIR:-$HOME/.pr-reviews}/prN"
python3 "$SK/scripts/render-report.py" "$S/prN-items.json" "$S" [<Artifact URL>]
```

- Artifact URL 을 주면 요약 리뷰에 링크 박스가 들어가고 `prN-link-comment.md` 가 생긴다. 주지 않으면(Artifact 없는 환경) 둘 다 없다.
- 출력은 `prN-review.html` · `prN-comments.md` · `prN-review.json`, 재리뷰이면 `prN-review-body.json` 이 더해진다.
- 위험 등급과 자동 머지 표시는 `$S` 의 `prN-files.txt`(변경 파일 목록), `prN-human-rules.tsv`(항상 사람이 보는 경로의 목록), `prN-checks.txt`(`gh pr checks` 의 출력)에서도 읽는다. `prepare.sh` 가 남기는 파일이고, 하나라도 없으면 오류다.
- 입력이 틀리면 틀린 칸을 전부 나열하고 파일을 쓰지 않는다. 모르는 칸 이름(오타)도 오류다.
- 생성한 HTML 은 `check-report.py` 의 자리표시자 검사를 스크립트가 먼저 돌린다. 출력 뒤에도 10단계의 기계 점검(`check-report.py`, `check-inline-lines.py`)을 그대로 돌린다.

## 문자열 규칙

- 텍스트 칸에서 `` `백틱` `` 구간은 HTML 에서 `<code>` 가 되고 Markdown 에는 그대로 남는다. 그 밖의 HTML 은 이스케이프된다.
- HTML 원문을 받는 칸은 둘뿐이다: `structure.figure_svg`·`items[].figure.svg`(SVG), `items[].compare_html`(`dupcheck.py --html` 출력).
- HTML 주석(`<!--`)이 든 칸은 오류다.
- SVG 는 도형·글자 태그만 쓴다. `script`·`foreignObject`·`a`·`image`, `on*` 속성, 문서 밖을 가리키는 `href`, `javascript:`·`data:` 주소, `style` 의 `url()` 은 오류다. `compare_html` 은 `dupcheck.py --html` 이 내는 태그(`div`·`figure`·`figcaption`·`pre`·`code`·`mark`·`p`)와 `class` 속성만 쓴다.
- 한 문장은 마침표로 끝낸다. 항목 제목(`title`)은 마침표 없이 쓴다. 스크립트가 필요한 곳에서 마침표를 붙인다.
- 규칙 12 는 그대로다. 추측 표현은 스크립트가 걸러 주지 않는다. 10단계의 `check-report.py` 가 목록을 낸다.

## 최상위 칸

| 칸 | 필수 | 뜻과 허용 값 |
|---|---|---|
| `pr` | 예 | PR 번호(정수) |
| `repo` | 예 | `owner/name`. 1단계 `prepare.sh` 요약의 레포 값이다. 보고서 머리와 게시 명령에 쓰인다 |
| `title` | 예 | 보고서 제목의 주제. `PR #N <title> 리뷰` 로 쓰인다 |
| `base` | 예 | `{"ref": "develop", "sha": "ae544bbcc"}`. sha 는 보여 줄 길이로 적는다 |
| `head` | 예 | 소문자 16진수 40자 전체 sha. `commit_id` 가 된다. 보고서에는 앞 9자만 나온다 |
| `date` | 예 | `YYYY-MM-DD` |
| `change` | 예 | `{"files", "additions", "deletions"}` 정수 셋. `src`·`tests` 를 같이 주면 "(src n · tests m)" 이 붙는다. `note` 문자열을 주면 괄호 안이 그 문자열이 된다 |
| `intent` | 예 | 변경 의도, 구현 의도, 대조 결과. 아래 「의도」 |
| `risk` | 예 | 위험 등급을 계산할 사실. 등급 자체는 적지 않는다. 아래 「위험」 |
| `verdict_note` | 아니오 | 판정 한 줄 뒤에 붙는 문장(인수 조건 확인 결과 등). 판정 자체는 적지 않는다. 스크립트가 항목에서 계산한다(아래 「판정 계산」) |
| `dup_note` | 아니오 | 판정 상자 「중복·미재사용」 줄 뒤에 붙는 문장 |
| `pr_body_correction` | 아니오 | PR 본문 정정 요청. 8절 끝 줄과 요약 리뷰 7항이 된다 |
| `structure` | 예 | 1절. `figure_svg`(SVG 원문), `figure_caption`(그림 설명)은 필수다. `note` 는 선택이고 원인 없음 줄 뒤 또는 원인 앞에 붙는다 |
| `causes` | 아니오 | 구조 원인 배열. 없으면 1절은 「원인 없음. 결함은 전부 국소다.」 이다 |
| `questions` | 아니오 | 결정 필요 배열. 없으면 0절은 「없음.」 이다 |
| `items` | 아니오 | 결함·관찰 항목 배열. 절 배치는 `kind` 가 정한다 |
| `architecture` | 예 | 4절 표 |
| `reused` | 아니오 | 7절 표. `[{"where": "파일:줄", "what": "재사용한 것"}]`. 없으면 「없음.」 이다 |
| `verification` | 예 | 8절 표 |
| `candidates` | 아니오 | 후보 처리표. 행이 없으면 「후보 없음」 한 행이 들어간다 |
| `rereview` | 재리뷰일 때 | 이전 항목 상태표, 헤더·판정 상자·요약 제목의 재리뷰 표시 |

## 의도 `intent`

리뷰가 diff 를 무엇에 대조했는지 적는다. 변경 의도는 PR 이 적은 것이고, 구현 의도는 리뷰어가 diff 에서 읽은 것이다.

| 칸 | 필수 | 뜻과 허용 값 |
|---|---|---|
| `change` | 예 | 변경 의도. PR 본문과 연결 이슈가 적은 목적(무엇을 왜 바꾸는가)을 한두 문장으로 옮긴다. 리뷰어의 해석을 더하지 않는다 |
| `source` | 예 | 변경 의도의 출처. PR 본문의 절 이름, 이슈 번호. 연결 이슈가 없으면 「연결 이슈 없음」 을 함께 적는다 |
| `implementation` | 예 | 구현 의도. diff 가 그 목적을 이루는 방법(어느 계층에 무엇을 더하거나 바꿨는가)을 4단계 지도에서 한두 문장으로 요약한다 |
| `mismatches` | 아니오 | 변경 의도와 diff 가 어긋나는 곳. `[{"side": "diff 에만 있음", "text": "...", "item": "M1"}]`. `side` 허용 값: `본문에만 있음`(본문이 적은 변경이 diff 에 없다) · `diff 에만 있음`(diff 의 변경을 본문이 적지 않았다). `item` 은 같은 어긋남을 다룬 항목 ID 이고 선택이다. 배열이 비어 있으면 「의도 일치」 다 |

어긋남으로 올리는 것은 동작, 계약, 사용자에게 보이는 것을 바꾸는 변경이다. 동작을 바꾸지 않는 내부 정리(이름 바꾸기, 헬퍼 추출, 포맷)는 본문이 적지 않아도 `diff 에만 있음` 으로 올리지 않는다. 어긋남이 결함이면 항목으로도 적고 `item` 에 그 ID 를 적는다. 결함이 아니면 `mismatches` 에만 남기고 `pr_body_correction` 으로 본문 정정을 요청한다.

본문과 연결 이슈가 목적을 적지 않았으면 `change` 에 그 사실을 적고, diff 의 변경을 `diff 에만 있음` 으로 올린다.

## 위험 `risk`

위험 등급을 계산할 사실을 적는다. 등급은 적지 않는다. 스크립트가 계산한다(아래 「위험 등급 계산」).

| 칸 | 필수 | 뜻과 허용 값 |
|---|---|---|
| `low_kinds` | 아니오 | 변경 **전체**가 속하는 낮음 종류의 배열. 허용 값: `문서`(`.md` · `.mdx` · `.rst` 파일. `src/` 아래에서는 `README.md` 만 든다. 코드가 실행 중에 읽는 글 파일과 의존성 목록은 문서가 아니다. 에이전트 지시 파일인 `.claude/` 아래의 파일, `CLAUDE.md`, `AGENTS.md` 는 문서가 아니라 `내부 전용` 이다) · `문구`(사용자에게 보이는 글자만 바꾼다. 모델 프롬프트와 지시문의 글자는 동작을 바꾸므로 여기에 들지 않는다) · `테스트`(`tests/` · `__tests__/` · `e2e/` 아래의 파일과 `*.test.*` · `*.spec.*` 파일) · `내부 전용`(제품 사용자에게 닿지 않는 개발 도구 · 스크립트 · 스킬) · `플래그 뒤 추가`(꺼진 플래그 뒤에만 더하고 기존 경로를 바꾸지 않는다). 변경의 일부라도 이 종류들 밖이면 비운다. 비어 있으면 일반 제품 변경이다 |
| `basis` | 예 | 분류 근거 한두 문장. 어느 파일이 어느 종류에 속하는지, 또는 어떤 동작을 바꾸는 제품 변경인지 적는다 |
| `high` | 아니오 | 높음 사유의 배열. `[{"reason": "되돌릴 수 없는 변경", "where": "파일:줄", "text": "..."}]`. `reason` 허용 값: `되돌릴 수 없는 변경`(데이터를 지우거나 바꾸는 마이그레이션, 이미 밖으로 나간 계약의 변경) · `권한·테넌트 격리·데이터 누출`(결함이 나면 그 보장에 닿는 변경) |
| `person_reason` | 아니오 | 등급이 낮아도 사람이 봐야 하는 이유 한 문장. 기계 검증과 이 리뷰가 무엇을 놓치는지 적을 수 없을 때 쓴다 |
| `revert` | 예 | 되돌리는 방법 한 문장. 머지 커밋을 되돌리는 것으로 충분한지, 더 할 일(마이그레이션 되돌리기, 캐시 삭제, 플래그 끄기)이 있는지 적는다 |

## 항목 `items[]`

| 칸 | 필수 | 뜻과 허용 값 |
|---|---|---|
| `id` | 예 | `J1` · `M-11` 꼴(대문자 + 번호). JSON 안에서 유일해야 한다 |
| `kind` | 예 | `critical`(2절) · `major`(2절) · `dup`(3절) · `reuse`(3절) · `arch`(4절 발견) · `minor`(5절) · `observation`(6절) |
| `how` | 예 | 확인 방법 chip 배열. 허용 값: `재현됨` · `코드 대조` · `git 대조` · `계약 검사` · `변이 실행` · `이전 리뷰 유지` · `기존 실패` · `결정으로 내림`. 배열 순서대로 chip 이 나온다 |
| `title` | 예 | 한 문장 결론(h3) |
| `where` | 예 | 파일:줄 문자열 또는 문자열 배열. 배열은 " · " 로 이어진다 |
| `evidence` | 예(`compare_html` 이 없을 때) | 재현 note(테스트 이름 + 관측값), 대조 결과, 변이 결과, 관찰의 판단. 행 이름은 `evidence_label` 이 정한다 |
| `evidence_label` | 아니오 | 행 이름. 기본값: critical·major 는 `재현`, minor·arch 는 `how` 에 `재현됨` 이 있으면 `재현`, `변이 실행` 이 있으면 `변이`, 아니면 `대조`, dup·reuse 는 `증거`, observation 은 `판단` |
| `rows` | 아니오 | 증거 아래 추가 행. `[{"label": "규칙", "text": "..."}]` |
| `compare_html` | dup 은 예 | `dupcheck.py --html` 출력 원문. dup·reuse 에만 쓴다. `evidence` 를 함께 주면 비교 블록 아래 문단이 된다 |
| `figure` | 아니오 | 항목 안의 그림. `{"svg": "...", "caption": "..."}` |
| `proposal` | 아니오 | 제안 1개. 있으면 `decision` 이 필수다(규칙 11). 없으면 제안 행과 「제안 근거」 상자가 없다 |
| `decision` | `proposal` 이 있을 때 | 결정 기록 6항. 아래 「결정 기록」 |
| `cause` | 아니오 | 속한 구조 원인 ID(`원인 A`). 제안 행은 자동으로 「원인 A 참조」 가 되고 `proposal`·`decision` 은 쓰지 않는다 |
| `question` | 아니오 | 묶인 결정 필요 ID(`Q1`). 제안 행은 「Q1 결정 뒤」 가 된다. 선택지 안에서만 성립하는 수정안을 `proposal` 에 더하면 「Q1 결정 뒤. <수정안>」 이 된다 |
| `regression_of` | 아니오 | 회귀 사슬. `{"prev": "J2", "commit": "<고친 커밋 sha>"}`. 0절의 사슬 표와 요약 리뷰의 「회귀 사슬」 줄이 된다. `question` 이 없어도 나온다 |
| `inline` | critical·major 는 예 | `{"path": "...", "line": 정수}`. 여러 줄이면 `start_line` 을 더한다. 인라인은 critical·major 에만 달린다. `이전 리뷰 유지` 항목에는 쓰지 않는다(이전 인라인이 게시돼 있다) |
| `chip_note` | 아니오 | id chip 뒤의 작은 글씨(예: 합의 출처) |
| `decided_source` | `결정으로 내림` 일 때 | 코멘트 ID, 또는 결정 날짜와 결정자 역할 |

`kind` 별 제약:

- critical·major 의 `how` 에는 `재현됨` 이 있어야 한다. 재리뷰에서 이전 항목이 새 head 에 그대로이면 `이전 리뷰 유지` 로 대신한다.
- `기존 실패` 와 `결정으로 내림` 은 observation 에만 붙는다. 판정 수에 세지 않는 항목이기 때문이다.
- observation 에 `proposal` 과 `decision` 은 같이 쓸 수 있다. `cause`·`question`·`inline`·`regression_of` 는 쓰지 않는다.
- `이전 리뷰 유지`·`regression_of` 는 `rereview` 가 있을 때만 쓴다.

## 결정 기록 `decision`

제안 한 줄에 붙는 6항이다. 6항 중 하나라도 비면 오류다.

| 칸 | 필수 | 뜻 |
|---|---|---|
| `segment` | 예 | 결함이 4단계 지도의 어느 구간에서 오는가. 파일:줄 |
| `alternatives` | 예 | 문자열 배열. 첫 문자열이 「채택」(고른 길 + 이유 한 문장)이고 나머지는 「기각」(저울질한 길 + 기각 이유 한 문장)이다. 채택이 둘이면 `{"text": "...", "pick": true}` 객체로 적는다 |
| `single_reason` | 대안이 1개일 때 | 길이 하나뿐인 이유. 대안이 둘 이상이면 쓰지 않는다 |
| `basis` | 예 | 제안이 지키는 규칙 원문 또는 선례. 파일:줄 |
| `fitness` | 예 | `{"exists": "돌린 rg 명령과 결과", "layer": "그 계층에서 그 값을 읽어도 되는가", "resolves": "결함이 없어지는 이유"}` 셋 모두 필수 |
| `cost` | 예 | 바뀌는 파일 수·시그니처. PR 범위 안인가 밖인가 |
| `enforcement` | 예 | 강제 수준과 더 높은 수준이 안 되는 이유 |

템플릿의 `details.why` 는 5행이고 SKILL.md 는 6항이다. 렌더러는 템플릿 구조를 그대로 두고 「비용」 행 뒤에 「강제 수준」 행을 같은 마크업으로 더한다.

## 구조 원인 `causes[]`

| 칸 | 필수 | 뜻 |
|---|---|---|
| `id` | 예 | `원인 A` 꼴 |
| `how` | 예 | 확인 방법 chip 배열 |
| `title` | 예 | 그 원인을 만든 설계 결정 한 문장 |
| `rule` | 예 | 위반한 규칙 원문. 파일:줄 |
| `alt_site` | 예 | 레포에 이미 있는 대안 자리. 파일:줄 |
| `root_fix` | 예 | `{"text": "...", "in_scope": true\|false, "decision": {...}}`. `in_scope` 는 PR 범위 안인지 여부다 |
| `symptom_fix` | 예 | `{"text": "...", "decision": {...}}`. 권하지 않으면 `"recommended": false` 를 주고 `decision` 을 뺀다 |

「결함」 행(설명되는 결함 ID 와 확인 방법)은 `items[].cause` 를 가리키는 항목에서 계산한다. 규칙 6 에 따라 항목이 2건 미만이면 오류다.

## 결정 필요 `questions[]`

| 칸 | 필수 | 뜻 |
|---|---|---|
| `id` | 예 | `Q1` 꼴 |
| `decider` | 예 | `저자` · `제품` · `인프라` |
| `question` | 예 | 「무엇을 우선하는가」 꼴 한 문장 |
| `options` | 예 | 2~4개. 각 항목 `{"name": "A", "current": true, "gains": "...", "loses": "...", "remaining": ["J1"]}`. `loses` 는 비어 있으면 안 된다(규칙 15). `current` 는 하나에만 붙인다. `remaining` 은 항목 ID 배열이고 없으면 `[]` 다 |
| `prior_chains` | 아니오 | 이전 리뷰까지 이 질문에 묶인 회귀 사슬의 수. 기본값은 0 이다. 재리뷰에서는 이전 리뷰의 `prN-items.json` 에서 같은 질문의 `prior_chains` 와, 그 질문에 묶이고 `regression_of` 가 있는 항목 수를 더해서 적는다 |
| `opinion` | 아니오 | 리뷰어 의견 한 줄과 근거. 없으면 「의견 없음. 결정자가 고른다」 가 들어간다 |

「묶인 항목」 행은 `items[].question` 에서 계산한다.

## 재리뷰 `rereview`

| 칸 | 필수 | 뜻 |
|---|---|---|
| `prev_head` | 예 | 이전 head sha(7~40자) |
| `round` | 예 | 이번 리뷰가 몇 회째인가(정수, 2 이상). 이전 리뷰의 회차에 1을 더한다. 첫 리뷰가 1회째다. 읽는 곳은 `rereview.md` 5번에 있다 |
| `previous` | 예 | 이전 항목 상태표의 행. `{"id": "M2", "prev_class": "마이너", "status": "해소", "how": "재현 테스트 실패", "status_note": "...", "count": 1}`. `prev_class` 허용 값: `구조 원인` · `크리티컬` · `메이저` · `마이너` · `중복` · `미재사용` · `아키텍처` · `관찰`. `status` 허용 값: `해소` · `잔존` · `결정으로 내림`. `status_note` 는 HTML 상태표의 상태 칸에서 상태 뒤에 붙는다. `잔존` 행은 `items` 에 같은 ID 와 `이전 리뷰 유지` chip 을 가진 항목이 있어야 한다(구조 원인은 `causes` 의 같은 ID). 한 행에 ID 를 묶었으면 `count` 에 그 수를 준다(기본 1). 요약 리뷰의 「이전 n건」 은 관찰이 아닌 행의 `count` 합이다 |
| `resolved_inline` | 아니오 | 지울 이전 인라인. `[{"id": 정수, "note": "..."}]`. 코멘트 초안의 DELETE 목록이 된다 |

## 검증 `verification`

| 칸 | 필수 | 뜻 |
|---|---|---|
| `ruff` | 아니오 | ruff 행의 결과. 없으면 그 행이 없다 |
| `suites` | 아니오 | `[{"label": "API", "command": "...", "passed": 2291, "log": "prN-suite-api.log", "detail": "..."}]`. `passed` 의 합이 「기존 테스트 통과」 타일이다 |
| `checks` | 아니오 | 그 밖의 검사 행. `[{"check": "...", "result": "...", "ok": true}]` |
| `existing_failures` | 예 | `{"count": 0, "detail": "..."}`. `count` 가 0 이 아니면 `detail` 에 테스트 id 와 로그를 적는다 |
| `safety` | 예 | 안전 사실. `{"fact": "...", "ladder": 4, "log": "prN-safety.log", "evidence": "..."}`. 사다리 4 이상이면 `log` 가 필수이고 「증명됨 n/5」 로 나온다. 3 이하이면 `stopped_at`(어디서 멈췄나)이 필수이고 「미증명(사다리 n)」 으로 나온다 |
| `resolved_risks` | 아니오 | 확인하고 해소한 위험. `[{"risk": "...", "how": "...", "ladder": 4}]`. 사다리 3 이하는 오류다(규칙 14) |
| `mutation` | 아니오 | `{"checked": 7, "survived": 4, "detail": "M2 의 3개 · M3 의 1개", "log": "..."}`. 없으면 「없음」 이다 |
| `repro_tests` | 아니오 | `[{"file": "...", "passed": 3, "total": 3, "covers": "J1", "log": "..."}]`. `total` 을 빼면 `passed` 와 같다. 합이 재현 테스트 타일의 `N/N` 이다 |
| `reviews_seen` | 예 | 「CodeRabbit · 사람 리뷰」 행의 문장 |

`architecture` 의 `lint_imports` 는 4절 표와 8절 표가 같이 쓴다. 다른 칸: `importlinter_change` · `vocabulary` · `ports`(문자열, 필수), `extra_rows`(4절 표에 더하는 행, `verification.checks` 와 같은 꼴).

## 후보 처리표 `candidates`

- `note`(선택): 표 위에 놓는 한 줄(interrogate 구성 등).
- `rows[]`: `{"source": "code-review", "candidate": "...", "action": "반영", "ref": "M1"}`.
  - `reason` 은 `반영`·`관찰` 에서도 줄 수 있고, 처리 칸에 괄호로 붙는다.
  - `action` 은 `반영`(`ref` 필수, 관찰이 아닌 항목) · `관찰`(`ref` 필수, 관찰 항목) · `기각`(`reason` 필수)이다.
  - 표의 처리 칸에는 템플릿 형식대로 「반영 → M1」 · 「관찰 → O1」 · 「기각」 + 이유로 나온다.

## 계산되는 것

| 산출 | 계산 |
|---|---|
| 카운트 타일 | 결정 필요·구조 원인·크리티컬·메이저·중복+미재사용·아키텍처·기타 마이너는 항목 수다. 재현 테스트는 `repro_tests` 의 `passed 합/total 합` 이다. 기존 테스트 통과는 `suites[].passed` 의 합이다 |
| 판정 상자 | 판정 줄(수는 항목에서), 위험 등급, 자동 머지, 결정 필요(질문), 중복·미재사용, 아키텍처, 구조, 안전 사실. 「검증 방식」 줄은 템플릿 고정 문장이다 |
| 의도 블록 | `intent` 의 변경 의도(출처), 구현 의도, 대조 결과(일치 또는 불일치 수와 목록). 카운트 타일 뒤에 놓인다 |
| 요약 리뷰의 위험 · 의도 단락 | 판정 줄 뒤에 위험 등급, 자동 머지, 변경 의도, 구현 의도, 의도 대조가 한 단락씩 나온다 |
| 요약 리뷰 표 | 관찰을 뺀 항목마다 한 줄. 내용 칸은 `title` + `evidence` + 제안이다. 확인 방법 칸은 `how` 다 |
| 인라인 코멘트 | `inline` 이 있는 항목마다 한 건. 본문은 「심각도 + 제목」 · 증거 · 제안 순서다 |
| 링크 코멘트 | `publish.md` 의 형식. 「담긴 것」 은 위 수치에서 만든다 |
| 리뷰 회차 줄 | 재리뷰일 때만 나온다. 「`rereview.round` 회째 리뷰」. 3회째부터 열린 항목이 남아 있으면 「수정을 더하기 전에 접근을 다시 본다」 가 붙는다 |
| 기록 주석 | 요약 리뷰 본문의 마지막 줄 `<!-- review-pr-record {...} -->`. head · 판정 · 위험 등급 · 자동 머지 표시 · 충족하지 못한 조건 · 리뷰 회차가 들어간다. `scripts/review-stats.py` 가 머지된 PR 에서 읽는다 |

## 판정 계산

스크립트가 위에서부터 처음 맞는 줄을 판정으로 쓴다. JSON 에 `verdict` 칸은 없다.

1. 어느 질문에서 `prior_chains` 와, 이번 입력에서 그 질문에 묶이고 `regression_of` 가 있는 항목 수의 합이 2 이상이다(같은 질문의 두 번째 회귀 사슬. 이전 리뷰의 사슬도 센다) → `구조 재검토 필요`
2. `root_fix.in_scope` 가 false 이고 `symptom_fix.recommended` 가 false 인 구조 원인이 있다 → `구조 재검토 필요`
3. 구조 원인이 있거나 크리티컬·메이저가 1건 이상이다 → `머지 전 수정 필요`
4. 결정 필요 항목이 있다 → `결정 후 머지 가능`
5. 그 밖 → `머지 가능`

## 위험 등급 계산

스크립트가 위에서부터 처음 맞는 줄을 등급으로 쓴다. JSON 에 등급 칸은 없다. 등급은 저자가 아니라 변경에서 정한다.

1. `risk.high` 가 1개 이상이다 → `높음`(사람 승인 2명)
2. 변경 파일이 「항상 사람이 보는 경로」 에 맞는다, 또는 `risk.low_kinds` 가 비어 있다, 또는 `risk.person_reason` 이 있다 → `보통`(사람 승인 1명)
3. 그 밖 → `낮음`(사람 승인 0명)

「항상 사람이 보는 경로」 는 경로 목록의 정규식이다. 레포 기본 브랜치에 `.claude/review-pr-human-paths.tsv` 가 있으면 그 목록이고, 없으면 스킬의 `reference/human-paths.tsv`(기본 목록)다. `prepare.sh` 가 고른 목록을 `prN-human-rules.tsv` 로 남긴다. PR 이 바꾼 목록은 쓰지 않는다. 스크립트가 `prN-files.txt` 의 경로마다 맞춰 본다. 테스트 파일도 예외 없이 맞춘다. git 이 따옴표로 묶어 낸 경로와, 보이지 않는 문자나 줄 구분 문자가 든 경로는 해석하지 않고 맞은 것으로 센다. 이름을 바꾼 파일은 옛 경로와 새 경로를 모두 본다. 레포의 목록 파일을 바꾸는 PR 도 맞은 것으로 센다.

## 자동 머지 표시

아래 조건을 모두 충족하면 「자동 머지: 가능(커밋 <head 9자> 기준)」 이 나오고, 아니면 「불가」 와 충족하지 못한 조건이 나온다. 이 줄은 표시다. 스크립트와 리뷰는 PR 을 승인하거나 머지하지 않는다. CI 는 리뷰 뒤에도 바뀌므로, 표시에는 `prN-checks.txt` 를 읽은 시각(파일의 수정 시각, UTC)이 함께 나온다.

| 조건 | 계산 |
|---|---|
| 위험 등급 낮음 | 위 「위험 등급 계산」 |
| 열린 항목 없음 | 결정 필요 · 구조 원인 · 크리티컬 · 메이저 · 중복 · 미재사용 · 아키텍처 · 마이너의 합이 0 이다. 관찰은 세지 않는다 |
| 의도 일치 | `intent.mismatches` 가 비어 있다 |
| CI 통과 | `prN-checks.txt` 에 `fail` · `cancel` · `pending` 이 없고 `pass` 가 1건 이상이다 |

## 일관성 검사

- `items[].cause`·`question`·`regression_of.prev`, 선택지의 `remaining`, 후보 처리표의 `ref`, `intent.mismatches[].item` 은 실제 ID 를 가리켜야 한다.
- `rereview.previous` 의 `잔존` 행마다 같은 ID 의 `이전 리뷰 유지` 항목이 `items` 에 있어야 한다(구조 원인은 `causes`). 없으면 오류다. 옮기지 않은 잔존 항목은 판정과 자동 머지 표시에서 빠지기 때문이다.
- `risk.low_kinds` 가 `문서` · `테스트` 로만 이루어져 있으면 스크립트가 `prN-files.txt` 의 파일마다 그 종류에 드는지 대조한다. 들지 않는 파일이 있으면 오류다.

## 스크립트가 만들지 않는 것

- 항목 내용 자체(재현, 대조, 제안, 결정 기록)와 SVG 그림. 리뷰어가 쓴다.
- 요약 리뷰의 「구조 진단」 원인 설명을 넘는 서술과 「제안」 목록. 요약 표의 내용 칸에 제안이 들어간다.
- 이전 항목을 후보 처리표 행으로 자동 올리는 일. 필요하면 `candidates.rows` 에 적는다.
- `prN-published.json`, 게시.

## 예시

아래 JSON 은 첫 리뷰의 최소 꼴이다. 크리티컬·메이저 하나(인라인 포함), 마이너 하나, 관찰 하나를 가진다.

```json
{
  "pr": 1234,
  "repo": "owner/name",
  "title": "예시 기능",
  "base": {"ref": "develop", "sha": "ae544bbcc"},
  "head": "0123456789abcdef0123456789abcdef01234567",
  "date": "2026-11-30",
  "change": {"files": 5, "additions": 120, "deletions": 8, "src": 3, "tests": 2},
  "intent": {
    "change": "조회 API 가 조직 범위 안의 행을 정렬해서 돌려주게 한다.",
    "source": "PR 본문 「요약」 · 이슈 #1000",
    "implementation": "조회 쿼리에 정렬 칸을 더하고, 새 조회 경로 `x/query.py` 가 저장소를 직접 읽는다.",
    "mismatches": [{"side": "diff 에만 있음", "text": "캐시 모듈 `x/cache.py` 를 더했다. 본문은 캐시를 적지 않았다.", "item": "O1"}]
  },
  "risk": {
    "low_kinds": [],
    "basis": "조회 경로의 동작을 바꾸는 일반 제품 변경이다.",
    "high": [{"reason": "권한·테넌트 격리·데이터 누출", "where": "`api/src/app/x/query.py:42`", "text": "새 조회 경로가 조직 범위 필터를 지나야 하는 자리다."}],
    "revert": "머지 커밋을 되돌리면 된다. 데이터 변경은 없다."
  },
  "verdict_note": "연결 이슈 #1000 의 인수 조건 3개를 확인했다.",
  "structure": {
    "figure_svg": "<svg role=\"img\" aria-label=\"요청이 검사 없이 저장소로 가는 경로\" viewBox=\"0 0 400 80\"><g font-size=\"12\" fill=\"currentColor\"><text x=\"10\" y=\"40\">요청 → 저장</text></g></svg>",
    "figure_caption": "경로 지도. 요청은 범위 검사를 지나지 않고 저장소에 닿는다."
  },
  "items": [
    {
      "id": "J1", "kind": "major", "how": ["재현됨"],
      "title": "새 경로가 범위 필터를 지나지 않아 다른 조직의 행을 읽는다",
      "where": "`api/src/app/x/query.py:42`",
      "evidence": "`test_j1_other_org_row_is_returned`: 반환 행 수 `1`(기대 0). 로그 `pr1234-repro-x.log`.",
      "proposal": "기존 `scope_filter` 를 `query.py:40` 에서 부른다.",
      "decision": {
        "segment": "조회 구간. `query.py:35-48`",
        "alternatives": ["`scope_filter` 를 부른다. 기존 경로와 같은 보장을 쓴다.", "저장소 안에서 조직 id 를 다시 검사한다. 검사가 두 곳이 된다."],
        "basis": "`api/CLAUDE.md` 의 범위 규칙, `search/query.py:20` 의 선례.",
        "fitness": {
          "exists": "`rg -n \"def scope_filter\" api/src` → `common/scope.py:12` 1건.",
          "layer": "application 계층이 domain 함수를 부른다. 계약을 어기지 않는다.",
          "resolves": "필터가 붙으면 다른 조직의 행이 빠진다. 제안 적용 뒤 같은 테스트가 0 을 낸다."
        },
        "cost": "1파일 1줄. PR 범위 안.",
        "enforcement": "테스트. 범위 밖 행을 단정하는 테스트가 실패로 만든다."
      },
      "inline": {"path": "api/src/app/x/query.py", "line": 42}
    },
    {
      "id": "M1", "kind": "minor", "how": ["코드 대조"],
      "title": "상수 `LIMIT` 이 docstring 의 숫자와 다르다",
      "where": "`api/src/app/x/query.py:10`",
      "evidence": "docstring(`:5`)은 20, 상수(`:10`)는 50 이다."
    },
    {
      "id": "O1", "kind": "observation", "how": ["코드 대조"],
      "title": "캐시 키에 조직 id 가 들어 있지 않다",
      "where": "`api/src/app/x/cache.py:7`",
      "evidence": "이 캐시는 조직별 프로세스에서만 쓴다(`app.py:30`). 결함으로 세지 않는다."
    }
  ],
  "architecture": {
    "lint_imports": "11 kept · 0 broken",
    "importlinter_change": "없음",
    "vocabulary": "해당 없음",
    "ports": "새 포트 없음"
  },
  "verification": {
    "ruff": "All checks passed",
    "suites": [{"label": "API", "command": "uv run pytest tests/x", "passed": 310, "log": "pr1234-suite-api.log"}],
    "existing_failures": {"count": 0},
    "safety": {"fact": "새 경로는 읽기 전용이다", "ladder": 4, "log": "pr1234-safety.log"},
    "repro_tests": [{"file": "test_zz_pr1234_review_repro_x.py", "passed": 1, "covers": "J1", "log": "pr1234-repro-x.log"}],
    "reviews_seen": "CodeRabbit 인라인 0건 · 사람 리뷰 0건"
  },
  "candidates": {"rows": [
    {"source": "code-review", "candidate": "`LIMIT` 이 docstring 과 다르다", "action": "반영", "ref": "M1"},
    {"source": "code-review", "candidate": "캐시 키에 조직 id 가 없다", "action": "관찰", "ref": "O1"}
  ]}
}
```
