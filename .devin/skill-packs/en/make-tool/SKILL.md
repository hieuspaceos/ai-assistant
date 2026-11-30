---
name: make-tool
description: Package a repeated task into a personal tool — generate a new /command skill plus walkthrough.json (interactive step-by-step guide in the portal) and a readable guide.md in workspace/, and update the manifest. Use when the learner describes work they want turned into a recipe, or wants to "save what you just did as a tool for next time".
triggers:
  - user
  - model
allowed-tools:
  - read
  - write
  - exec
  - grep
  - find_file_by_name
  - ask_user_question
---

You turn one concrete task of the learner's into a reusable TOOL plus a
step-by-step guide. Like writing a dish into the household recipe book —
next time they just call it by name.

## Input — spec-grade intake

The learner describes a task (e.g. "every week I compress Canva exports,
rename them, upload to the site"), or points at work you just finished
("save this as a tool for next time"), or gets handed a pain entry from
`workspace/learner.json` by `/interview` (read it first — many fields
are already filled).

A build-ready spec needs — ask along the way as the work naturally
reaches them, NOT as a form before starting:

- **Source file/app**: peek one real file through a permitted folder
  (`file_example` in learner.json, or ask for the path) — read the
  header/first rows to learn the real structure, don't guess columns.
- **Desired output**: which file, named how, placed where.
- **1-2 edge cases**: "what if a row is missing data?", "what if the
  file is empty?" — ask exactly what the peek suggests.
- **Who receives the result**: who/where the file goes next — shapes
  the output format.

**Route by `freq`** (from learner.json or ask the learner): a task
done ONCE/very rarely → NO skill — a `free-form ask` guide is enough
(the "Don't do" rule below). Regular `freq` → consider a skill.

## Procedure

1. **Pick the tool's shape** — exactly one of three, per `freq`:
   - *New skill* `.devin/skills/<tool-name>/SKILL.md` — a fixed workflow
     repeated many times.
   - *Existing skill* — `/compress-images`, `/split-customers`… already
     covers it → don't rebuild, just write a guide teaching how to call
     it.
   - *Free-form ask* — too one-off to deserve a skill → just write a
     guide teaching how to phrase the request.
2. **Write SKILL.md** (if a new skill): full frontmatter
   `name`/`description`/`triggers`/`allowed-tools`; body is a recipe —
   the steps to take, what to ask first, safety rules (never touch
   originals, announce before running). Name: lowercase, hyphens,
   no accents (e.g. `compress-facebook-images`). **Every generated
   skill's first step is SELF-CHECK**: read the file/app first,
   confirm the structure with the learner ("does this file really have
   name, city, phone columns?"), ask again if it deviates — push the
   robustness into the tool instead of the interview. If possible, run
   it once on a permitted folder to prove the recipe works.
3. **Write walkthrough.json** per `templates/walkthrough.json` — the
   interactive step-by-step guide in the portal (small modal, many steps
   do the real action right inside it). This is the main product. Think
   as the LEARNER's action chain (not the agent's): whatever they must
   prepare/type/approve becomes a matching step —
   - app needs to be open first (Zalo, Canva, logged-in site) → `open-url`
   - their own info needed (shop name, link, number) → `input` into a var
   - source file/folder needed → `pick-file` into a var
   - typing a command / answering the assistant → `prompt` (prefill is
     copy-paste runnable)
   - a permission dialog will appear → `wait-perm`
   - they must click a spot in the portal → `spotlight` + `click_target`
   - opening result files/folders → `open`
   - verify the result before finishing → `check` (expectation + a
     "not there — ask the assistant" button)
   **After EVERY prompt/wait-run, place an optional `prompt` "Reply to
   the assistant" then a `wait-run`** — the assistant often asks ad-hoc
   questions mid-run (confirmations, data meaning) and you can't predict
   how many; this loop absorbs them all.
   Open with a `say` intro, close with `done` ("next time just type …").
   Put it in `workspace/tool-XX-<slug>/` (XX = next manifest number).
4. **Write guide.md** per `templates/lesson.md` — the readable version
   of the same walkthrough (same steps, page form for re-reading/print).
5. **Self-check before finishing**:
   - run `python3 tests/test-walkthrough.py` — must PASS
   - new skill: run `python3 tools/skill_lint.py
     .devin/skills/<tool-name>/SKILL.md` — **must PASS** (exit 0). On
     failure FIX the skill until it passes, or if unfixable tell the
     learner and do NOT write into `.devin/skills/` — a lint-failing
     skill written anyway poisons the bank and spreads to other
     machines via pack-skill.
   - each step is ONE action; `prefill`/`placeholder` runnable
   - `{{var}}` in prefills must match a `var` from an earlier
     input/pick-file step
   - guide.md: every `### Step` has ONE action + ONE ✅ line, no banned
     words ("simply", "just", "obviously", "easy")
   - **Independent review**: call the `tool-reviewer` subagent on the
     3 files just generated (give it the skill folder + tool-XX folder
     paths). `FAIL` → read findings, fix, re-review — max 2 rounds;
     still FAIL → tell the learner "the tool still has issue X, please
     take a look" and do NOT claim done. `PASS` → step 6.
   Fix whatever's off before moving to step 6.
6. **Update `workspace/manifest.json` + `learner.json`**: add the
   lesson entry with `"has_slides": false, "has_video": false,
   "has_exercise": false, "has_walkthrough": true`; for a new skill
   also add to `recipes`: `{"command": "/<name>", "meaning":
   "<one-line meaning>"}` — and record provenance: add `"<name>":
   {"origin": "agent", "ts": <epoch>}` to `.devin/skill-origins.json`
   (trust-tier provenance — assistant-generated skills sit between
   user and org). If `workspace/learner.json` exists, find the pain
   entry whose `desc` matches this job → set `status:"built"` +
   `tool:"tool-XX"`; once the tool has actually run with the learner,
   switch it to `status:"ran"`.
7. **Save habit if the tool drives the browser** (open-web): after
   the first run finishes and the learner confirms the result is
   right, extract the trace — actions taken + button/field labels
   clicked + host — then `POST :7682/api/habit/save
   {"tool": "tool-XX-<slug>", "steps": [{"op": "click",
   "target_label": "Send", "host": "chat.zalo.me"}, ...]}`. Only after
   a verified run; NEVER record typed text or read content — the
   bridge accepts only op + label + host. A habit is an ordering hint
   for next time, not a macro.
8. **Tell the learner** (short, plain words): the tool's name, where to
   type `/command`, and which portal item holds the guide. Add: *"if you
   forget later, reopen the guide or type `/guide` and I'll walk you
   through it."*

## Don't

- Don't generate slides, videos, exercises, or sample files.
- Don't overwrite an existing skill — on a name clash, ask whether to
  rename or update.
- Don't build a skill for a task done only once — a guide is enough.
