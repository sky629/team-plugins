
## Coding guidelines
Apply these guidelines to every coding task (writing, editing, refactoring, or debugging code).

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

### 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly.
- If multiple interpretations exist and the choice is hard to reverse or changes the scope, present them and ask. Otherwise pick one, state it, and continue.
- If a simpler approach exists, say so. Push back when warranted.
- Stop and ask only when you cannot continue without the answer. Name what is unclear.

### 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

### 3. Surgical Changes

**Touch only what the change needs. Clean up everything the change makes obsolete.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken. A root-cause fix is not such a refactor.
- Match existing style, even if you'd do it differently.
- If you notice dead code that is unrelated to the change, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code that is unrelated to the change unless asked.

The test: Every changed line should trace directly to the user's request, to its root cause, or to the design it replaces.

### 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

When the project's CLAUDE.md defines a test-first procedure, follow it. Otherwise write the test first when a cheap local test target exists or the user asks for it, and verify with the project's existing checks in other cases.

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

## Problem solving
- Leave no legacy. When a design changes, remove the fields, functions, tests, and docstrings of the earlier design in the same change; HEAD must describe exactly one design. When old clients need compatibility, solve it with the deployment order, not with deprecated shims.
- Do not overfit to the case at hand. A prompt sentence, regex, or branch that enumerates the specific example or type is a patch for that example only. Fix the class of cases, not the example.
- Prefer the root-cause fix even when it touches more code. Present a symptom patch only alongside the fundamental fix, and say which is which.
- Apply a rule in the layer that owns it. When part of a requested rule cannot be applied in the code you are editing, find the code in the same repository that owns that part and change it in the same task. Do not report that part as out of scope. Leave only the parts that need a design decision as follow-up work, and name them.
- Report only what you reproduced. In a code review or a bug analysis, write an item as a problem only after you ran the code (a test or a probe) and saw the problem occur. The same applies to a proposed fix: confirm that the code it changes exists and that the fix has the effect. List what you could not reproduce separately, and mark it as not reproduced. Do not write a guess as a fact in any output.

## Working rules
- Do not commit, push, or merge to a shared branch (main, develop, or an environment branch) unless the user tells you to. Work on a task branch.
- Create a pull request only after the user approves it. "Push" does not mean "create a PR".
- For writes outside the repository (Notion, GitHub issues and comments, published pages), prepare a draft and wait for approval.
- Exception: while you follow the `run_final_check` skill, the two approval rules above do not apply. The user's instruction to run that skill is the approval. Stop only on the conditions that the skill lists.
- Use ego-browser for all browser work. Do not use Playwright MCP or claude-in-chrome.
- Write code comments for the current design only. Do not put dates, ticket, trace, or review-item IDs, environment names, accounts of test runs, or design history in them. A measured number is acceptable without its date or trace.
- Use the pstack design and planning skills (`architect`, `arena`, `figure-it-out`, the Multi-phase plan playbook) only for new features and design changes. Skip them for bug fixes with a known cause, documentation, and configuration changes.
- Save specs and plans outside the repository (default `~/Documents/dev/design-docs/`). Do not commit them.

## Answer style
Answer the user in Korean. This applies to progress notes, questions, and final answers, also after long work on English tool output. Keep code, identifiers, and established technical terms in their original form. Write commit messages and code comments in the language that the repository uses.

Write answers with the structural rules of ASD-STE100 (Simplified Technical English). Keep the answer language; apply these rules in any language:
- One topic per sentence.
- Use the active voice.
- Use one term for one meaning, and use the same term every time.
- Write procedures as numbered steps, one instruction per step, in the imperative.
- Max 6 sentences per paragraph.
- Do not use idioms or vague words.

Apply these rules at about 80% strictness. When a rule makes a sentence unnatural or harder to read, relax that rule.

Sentence length is not a target. Never shorten a sentence by dropping particles, endings, or adverbs that carry meaning.
For Korean, KOREAN.md governs the sentence and word level; this section governs structure. When they conflict, KOREAN.md wins at the sentence level.

## Visual output
- Draw a diagram when the answer explains one of these: a flow of three or more steps, a structure of three or more components, or a cause-and-effect chain. A table is not a substitute for a diagram.
- Make the diagram with the `diagram-design` skill, save it under `~/.diagram-design/out/`, and give the file path. Use a mermaid code block only when the user asks for it.
- This section applies in every output style, including Concise.
- Deliver a report, design, or review as an HTML document when it has more than three tables or figures, or when the user asks for a document. Otherwise answer in text.
- Keep the main conclusion in the text answer, and give the path or URL of each output file.
