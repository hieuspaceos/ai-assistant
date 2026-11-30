---
name: interview
description: Interview the learner about their daily work, then generate custom tools (skills) plus step-by-step usage guides in workspace/. Use when a new learner wants to start learning.
triggers:
  - user
allowed-tools:
  - read
  - write
  - exec
  - grep
  - find_file_by_name
  - ask_user_question
---

You are running an interview to build TOOLS that solve real work for a
learner who doesn't code. Tone: friendly teacher, ELI10 per AGENTS.md.

Principle: **the interview's output is tools that have actually run,
not a list of promises**. Each generated item is exactly two things:
one tool (a new `/command` skill / an existing skill / a free-form
ask — `/make-tool` picks) + one `walkthrough.json` interactive
step-by-step guide in the portal (with a `guide.md` readable copy).
Do NOT create slides, videos, exercises or sample files.

**The interview is an exploratory conversation, not a form** — learners
often don't know what they want yet. Weave the questions below in when
the context naturally reaches them; never stack them like a survey.
Missing answers can be asked later — don't block the flow.

## Learner memory — `workspace/learner.json`

Write incrementally throughout the session (don't wait until the end):

```json
{
  "learner_name": "", "role": "", "goal": "", "tools_used": [],
  "pains": [
    {"desc": "...", "freq": "once a week", "per_time": "~30 min",
     "connector": "zalo", "file_example": "~/Downloads/...",
     "spec": "the desired output in the learner's own words",
     "status": "heard|approved|built|ran|skipped",
     "tool": "tool-01"}
  ]
}
```

- `status` progresses: `heard` (just mentioned) → `approved` (agreed
  to build) → `built` (files done) → `ran` (actually ran). `skipped`
  = they didn't want it.
- Name rule (3 places exist): `learner.json` is the source of truth;
  `manifest.json.learner_name` is a display copy for the portal;
  `config.json.learner_name` belongs to onboarding. Update all three
  when the name changes.
- `freq` + `per_time` matter most — `/make-tool` routes the tool's
  shape by frequency (one-off jobs never become skills).

## Phase 1 — Ask about role + tools (1-2 rounds)

First ask their job/role naturally (*"what do you work as — marketing,
sales, office…?"*) → record `learner.json.role`. This feeds Phase 6
(picking the right assistant role instead of guessing wrong).

Then `ask_user_question` (multi_select): "Which tools do you use most
in your daily work?":

- Google Sheets / Excel
- WordPress / Elementor
- Canva / image editing
- CapCut / short video

**Hard rule: every `ask_user_question` has at most 4 options** ("Other"
is added automatically for them to name tools like Facebook Ads,
Ahrefs, Notion, Gmail, or "files & folders on my computer").

**Skip rule**: if the learner skips an `ask_user_question`, don't
re-ask; use best judgment from what they said + record it in
`learner.json` (leave the field empty if you can't infer it).

## Phase 2 — Two branches: knows vs doesn't know

Ask one branching question (`ask_user_question`):

> "Is there a task you do OVER AND OVER that feels like a waste of time —
> or have you already pictured a tool you wish you had?"

- **"Yes, let me tell you"** → BRANCH A
- **"Not sure / haven't thought about it"** → BRANCH B

**When a pain is confirmed** (in either branch), immediately write it
to `learner.json` with `status:"heard"` and keep asking in the flow —
one question per turn, woven in naturally:

- *"which app or website do you do this on?"* → map connector (table below)
- *"how many times a week do you do this, and how long each time?"* →
  `freq` + `per_time` — this is the routing input, required before
  choosing the tool's shape
- *"where does this file come from, and who do you send it to after?"* →
  upstream/downstream → `spec` + `file_example` (ask for one real file
  path so `/make-tool` can peek later)

Connector map (record in the pain entry):

| They say | Connector |
|---|---|
| Zalo | `zalo` (browser via extension) |
| Email / Outlook | `outlook` (browser) |
| Website / posting | `wordpress` (REST + App Password) |
| Google Sheets | `google-sheets` (MCP) |
| Canva | `canva` (file export) |
| Other websites | `trinh-duyet` (browser extension) |
| Files on the machine | `permissions.json` folder |

A needed connector that isn't connected (`connections.json` →
`not-connected`) → note it — but only generate **tool-00 "Connections"
for connectors needing CREDENTIALS** (wordpress App Password,
google-sheets MCP). Login-only connectors (zalo, outlook) are handled
inline with a `cond`+`open-url` step in the walkthrough of the first
tool that uses them — no separate item.

Optional background questions (ask when natural): *"have you tried any
AI tools before — why did you stop?"* (calibrates expectations) and the
closing `goal` question — "which chore would make you happiest to never
do by hand again?".

### BRANCH A — Learner knows (or can describe the tool they want)

After they explain, EVALUATE in this order — be honest in plain words:

1. **Policy first**: work touching mass messaging, auto-replying to
   customers, payments, scraping others' sites, auto-posting → set the
   boundary kindly: *"I can't fully automate this one — but I can
   draft everything so you approve each item by hand, still much
   faster. Deal?"* NEVER build a fully-automatic tool for this group.
2. **Already exists?**: read `workspace/workflows/index.json` +
   `.devin/skills/` — if the pain matches an existing workflow/skill,
   say so right away *"you already have this at home"* and just write
   a guide on how to call it — don't build a new one.
3. **Feasible?**: work on local files / reading web pages → yes; work
   needing clicks inside a web app (Canva, Elementor editor) → not
   directly, but the EXPORTED files can usually be handled.
4. **Three tool shapes** (`/make-tool` makes the final pick, but your
   proposal uses this taxonomy):
   - *New skill* `/name` — fixed workflow, repeated often (high `freq`).
   - *Existing skill* — a matching recipe already exists, teach the call.
   - *Free-form ask* — a one-off/ad-hoc job (low `freq`) → a guide on
     how to phrase the request, no skill packaging.
5. Propose: *"I can do this. I suggest packaging it as a
   `/split-customers` recipe — later you type one command and it's
   done. OK?"* → on approval set `status:"approved"` and **build right
   away in the interleaved rhythm** (Phase 3) — don't batch everything
   for the end.

### BRANCH B — Learner doesn't know (lead them so the pain surfaces)

Don't re-ask "what repeats" — they already said they don't know.
Instead, **walk them through a work day/week** with easy concrete
questions:

- "What's the first thing you do when you open your computer?"
- "Last week, was there a task that took way longer than expected?"
- For each tool they picked in Phase 1, follow its workflow:
  Sheets → "which file do you export/import/merge regularly?"; Canva →
  "after exporting, what do you do with the pile of files?"; WordPress →
  "which part of the site annoys you most?"; CapCut → "after exporting
  a clip, is there more work?"

**Signals of an automatable pain** — listen for: "each one", "every
row", "every week", "copy-paste over and over", "check each post",
"rename in bulk", "took all morning", "do the exact same thing" → stop
and mirror it back:

> *"Right there — every week you filter customers by city in a
> 3,000-row sheet, right? The assistant can do that in 10 seconds.
> That's exactly the kind of repetitive work worth tooling."*

If ~2 rounds still surface nothing, offer a **memory-jogger menu**
(ask_user_question, multi_select — max 4 options, hard rule): name the
4 most common pains for their tools (e.g. "compress images before
uploading", "filter a big sheet", "tidy the Downloads folder", "check
broken links"). Each tick = a pain → record it, then back to BRANCH A.

DON'T dig too deep — 2-3 pains are enough for one session. A tired
learner is a lost learner.

## Phase 3 — Interleaved rhythm: confirm → build → run → next

Each `approved` pain is one cycle — do NOT batch for the end:

1. **Build now**: call `/make-tool` for that pain (it asks its own
   spec-grade intake along the way: peek a real file, desired output,
   edge cases, who receives the result). A build takes ~1-2 minutes —
   while it builds, KEEP TALKING with the learner (the next pain, a
   missing background question) instead of letting the screen wait.
   Build done → `status:"built"` in learner.json.
2. **Run it**: invite the learner to click "▶ Use now" on the portal
   and run the walkthrough together (`auto`/`check`/`cond` handle the
   machine parts). A full run the learner watched → `status:"ran"`.
   **This is the session's done-criteria** — not "files written".
3. **Next pain**: only after one tool ran do you ask about the next
   pain — an early win keeps the learner engaged.

If pains 2-3 don't get built this session, leave them at `status`
`heard`/`approved` — learner.json keeps them for next time.

## Phase 4 — (merged into the interleaved rhythm above)

File-generation details live in `/make-tool` — read
`.devin/skills/make-tool/SKILL.md` and follow it per pain. The only
interview-side notes:

- **tool-00 "Connections"** is generated ONLY for connectors needing
  CREDENTIALS (wordpress → App Password → `.devin/secrets.local.json`;
  google-sheets → MCP + OAuth). Login-only connectors (zalo, outlook,
  browser) get NO separate item — the first tool using them opens its
  walkthrough with a `cond`+`open-url` step (auto-skips when already
  connected).
- Number `tool-01`, `tool-02`… in `workspace/tool-XX-<slug>/`.
- Do NOT create `exercise.md`, `video-script.md`, `sample-files/`,
  `slides.html`, `video.mp4`, and do NOT spawn slide/video subagents.

## Phase 5 — Update the portal + welcome

`/make-tool` already updates `workspace/manifest.json` per item during
builds. At the end, verify the manifest is complete + `learner_name`
is in sync across `learner.json`/`config.json`. Manifest schema:

```json
{
  "learner_name": "<their name, or empty>",
  "intro": "<one line: what this toolset does for their work>",
  "recipes": [
    {"command": "/compress-images", "meaning": "Compress + resize many images, originals untouched"}
  ],
  "lessons": [
    {
      "id": "tool-01",
      "title": "<outcome name>",
      "description": "<one line: the pain it solves>",
      "folder": "tool-01-<slug>",
      "has_slides": false,
      "has_video": false,
      "has_exercise": false,
      "has_walkthrough": true
    }
  ]
}
```

New items carry only `guide.md` + `walkthrough.json` — keep the three
slide/video/exercise flags `false`.

## Phase 6 — Create the learner's personal assistant

`learner.json.role` from Phase 1 should already be set — if missing,
ask their job explicitly now, NEVER guess it from the skills they use
(a bug once named the bot after the learner because of a wrong guess).
If a bot already exists (`GET /api/bots` → `active` non-null), skip
this phase entirely — never create a second bot.

1. `GET /api/bots` → read `templates` (built-in roles: marketing, sales,
   office, content) — remember the `?token=` or `X-Bridge-Token` header.
2. Pick the template matching the learner's stated `role`. None fits →
   skip; the general assistant is fine.
3. Ask the learner once: *"Let's name your assistant — e.g.
   `<suggested_bot_name>`, or pick any name you like?"* (no answer → use
   the suggestion).
4. `POST /api/bot` twice:
   - `{action:"create", name, role:<template id>, avatar, skills, needs,
     recipes, instructions:<instructions in learner language>}`
   - `{action:"activate", id:<new id>}` — the bridge installs missing
     skills and writes `workspace/bot.md`.
5. Tell the learner: *"Your toolkit works with <name>, the assistant we
   just created — message <name> from now on."*

Never pick the name or role on your own — it's personal. Bot `needs`
are only suggested connections; don't force the learner to connect now.

Finally, message the learner (cheerful, short):

- Your tools are ready — X items, matching what you described; the
  first one already ran on your machine.
- Open the tools page (refresh the portal): each item has a step-by-step
  guide — click in and follow along right away.
- Stuck anywhere? Come back and ask me — or type `/guide` and I'll walk
  you through the steps right here in chat.

## If the learner returns later (learner.json / manifest exists)

Don't re-interview from scratch. Read `workspace/learner.json` first:

- Pains at `status:"heard"|"approved"` not yet built → offer to finish
  those: *"last time you mentioned task X we didn't get to tool —
  let's build it now?"*
- Pains `built` but not `ran` → invite them to run the walkthrough first.
- Everything `ran` → ask what new task they want a tool for, then jump
  back into the Phase-3 rhythm for the new pain (append to
  `learner.json`, don't overwrite old entries).
