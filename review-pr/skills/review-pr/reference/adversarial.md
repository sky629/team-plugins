# 적대 검토 — pstack interrogate

`SKILL.md` 3단계의 조건에 해당할 때만 읽고 따른다. `SKILL.md` 의 용어·규칙·단계 번호를 그대로 쓴다.

스킬 파일을 찾는다:

```bash
ls "$HOME"/.claude/plugins/cache/cursor-plugins/pstack/*/skills/interrogate/SKILL.md 2>/dev/null | sort -V | tail -1
```

파일이 없으면(pstack 미설치) 이 소스를 건너뛰고 후보 처리표의 `candidates.note` 에 "interrogate: 미설치" 라고 적는다(설치 명령은 「플러그인 사전 고지」 절). 있으면 그 파일과, 같은 플러그인 폴더의 `docs/harness/claude-code.md`(Cursor 이름 → Claude Code 대응표)와 `skills/arena/SKILL.md` 를 읽고, interrogate 가 시키는 대로 arena Phase A 3·4항 → Phase B → Phase F 를 돌린다(Phase C·D·E 는 건너뛴다). Claude Code 의 `Skill` 도구는 pstack 스킬을 거부하고, interrogate 는 `disable-model-invocation` 이라 사용자가 부르지 않으면 모델이 꺼내지 못한다. 이 절차가 그 호출을 대신한다. 이 스킬에 맞춘 대응:

- 범위는 1단계의 PR 본문·커밋 로그와 `git -C "$S/prN-wt" diff "$B"...HEAD` 다. 의도는 PR 본문에서 한 문단으로 적는다(interrogate 의 in-your-own-words 단계). 불분명해도 사용자에게 묻지 않고, PR 본문에 적힌 범위까지만 의도로 둔다.
- 적대자(Phase A 3항)는 `~/.claude/rules/pstack-models.md`(`/pstack:setup-pstack` 이 쓰는 파일)의 `interrogate reviewers` 줄 항목 수만큼 띄운다(파일이나 줄이 없으면 arena 기본값 2명). `subagent_type: "general-purpose"`, `model`·`effort` 는 그 항목을 따른다(`opus xhigh` → `model: "opus"`, `effort: "xhigh"`; `inherit-parent`·`auto` 면 `model` 생략). 적대자마다 자기 worktree(Phase A 4항)를 준다: `git worktree add "$S/prN-adv-<k>" origin/pr-N --detach`. 그 worktree 에도 프로필의 「의존성 준비」를 적용한다. 브리프는 interrogate 의 것을 그대로 쓴다 — "Break this change. Prove each finding with a run against the real code… Report each finding with a title, the exact command, the output it printed, and the output the intent requires. Leave out anything you did not run… No findings is a valid result" — 에 범위·의도·자기 worktree 경로와 "재현 파일은 그 worktree 의 tests/ 아래에만 만들고 다른 파일은 고치지 않는다" 를 붙인다. 모두 한 메시지에서 띄운다(Phase B).
- Codex CLI 가 있으면 적대자 중 마지막 하나(k = 적대자 수)는 서브에이전트 대신 `codex exec` 로 돌린다. 브리프는 같은 것을 stdin 으로 넘기고, Claude 적대자와 같은 턴에 백그라운드로 띄운다. 모델은 리뷰어의 `~/.codex/config.toml` `model` 기본값이고 `-m` 으로 바꿀 수 있다. 출처에 적을 모델 이름은 `-m` 값, 없으면 `python3 -c 'import tomllib,os;print(tomllib.load(open(os.path.expanduser("~/.codex/config.toml"),"rb"))["model"])'` 로 읽는다. Codex CLI 가 없으면 그 적대자도 Claude 서브에이전트로 돌린다. 적대자 수는 같다.

  ```bash
  printf '%s' "$BRIEF" | codex exec -C "$S/prN-adv-<k>" --sandbox workspace-write --ephemeral -o "$S/prN-adv-<k>-codex.md" - 2>&1 | tee "$S/prN-adv-<k>-codex.log"
  ```

  `-o` 파일이 그 적대자의 보고서다. 처리(Phase F 재실행, 후보 처리표, worktree 점검·삭제)는 Claude 적대자와 같다.
- 끝난 뒤 적대자 worktree 마다 `git status --porcelain` 으로 재현 파일 밖의 변경이 없는지 본다. 발견마다 재현 파일을 `$S/prN-wt` 의 같은 디렉터리로 복사하되 이름을 `zz_prN_review_repro_adv<k>_<label>` 이 들어간 이름(Python 은 `test_zz_prN_review_repro_adv<k>_<label>.py`, JS·TS 는 `zz_prN_review_repro_adv<k>_<label>.test.tsx`)으로 바꾼다 — 그래야 8단계 lint 제외와 11단계 복사가 그 파일을 잡는다 — 그리고 적힌 명령을 그 이름으로 다시 돌려(Phase F) 출력이 같고 그 실패가 의도를 깨뜨릴 때만 후보로 남긴다. 같은 원인의 발견은 하나로 합친다.
- 남긴 발견을 후보 처리표에 올린다. 출처는 `interrogate(<적대자 모델>)`(Codex 면 `interrogate(codex <모델>)`) 로 적고, 둘 이상의 적대자가 독립적으로 낸 항목에는 `합의` 를 붙인다. 적대자마다 버린 발견 수와 이유를 표 머리에 한 줄로 적는다(interrogate 의 Dropped). 5·6단계에서는 합의 항목부터 확인한다.
- 규칙 1·4 는 그대로다. interrogate 지적도 6단계 재현 전에는 보고서에 넣지 않는다. 판정은 7단계가 한다. 적대자 worktree 는 11단계에서 `prN-wt` 와 함께 지운다.
