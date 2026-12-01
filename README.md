# Trợ Lý AI — an assistant that does real work, and teaches you to use it

An AI assistant that **does real work on your machine**: reads Zalo,
updates Google Sheets, processes files, posts to WordPress, builds web
pages — using your own signed-in browser, no code required.

And it's the only assistant that **teaches you how to use it**: on first
run it interviews you about your actual job → builds the **tools**
(skills) that solve your real pain points → and writes each one an
**interactive walkthrough** — a step-by-step modal in the portal where
every step does the real action (type the command, approve the dialog,
open the result) — served through a local web portal.

Audience: office workers who don't code (marketing, content, SEO,
design — Google Sheets, WordPress, Canva, CapCut). Windows is the
primary platform; macOS/Linux works via `start.sh`. Supports
**Vietnamese and English** — first-run onboarding asks for a language.

**Landing page:** https://troly.hieuspace.com — an animated "ask once,
the assistant remembers" story band, a real demo video, a B2B band
with five clickable mock screens (fleet dashboard, employee machine,
company pack, onboarding, offboarding), an FAQ, and download buttons
(macOS: single file `troly` (`scripts/build.sh` + sign-macos);
Windows: `troly-<ver>-win-portable.zip` — extract → `start.bat`, bundles
PSF-signed Python (`scripts/build-win-portable.sh`)). All screens are rendered in HTML/CSS — no
screenshots — and every CSS change must bump the `style.css?v=N`
query string (Cloudflare caches by URL).

## The learner experience

1. Install once following `SETUP.md` (Windows Terminal + Devin CLI +
   ttyd).
2. Double-click `start.bat` (or `bash start.sh`) → the portal opens in
   the browser.
3. **First-run onboarding**: pick a language (vi/en) → enter your name
   → pick an AI **"brain"** (see below) → choose folders the assistant
   may read → choose apps to connect. Writes
   `workspace/config.json` + `permissions.json`; installs the matching
   skill pack (`/phong-van` for vi, `/interview` for en) and writes the
   language's recipes into `manifest.json`.
4. Open the **💬 Ask the assistant** tab → type `/phong-van`.
   This tab has 2 modes: **Chat** (default — message bubbles,
   bold/italic/headings like Word) and **Terminal** (the brain's CLI
   via ttyd — **off by default**, toggle in Settings; skipping ttyd
   saves RAM). Chat goes through `tools/chat-bridge.py` → the ACP brain
   picked by `brain.json`.
   The chat itself: `＋` = start a fresh conversation
   (`/api/new-task` — history is kept, the marker is a boundary not a
   delete), `■` = stop the current turn, typing `/` opens a skill
   autocomplete menu, pasting a screenshot uploads it to
   `workspace/inbox/` and inserts the path, a message typed while the
   brain is busy queues (max 1) and sends itself when done, paths the
   assistant mentions get a 📂 chip to reveal them in Finder/Explorer,
   and brain crashes surface as friendly error cards (raw stderr goes
   to `.logs/brain-stderr.log`, never to the chat).
   Permission cards have a 10-minute TTL (an expired card greys out and
   tells the brain it timed out — nothing hangs forever), a **"don't
   ask again"** checkbox that builds a *standing rule* auto-approving
   the exact same action next time, a **"Cho phép trong tác vụ"**
   button (two-click confirm) that grants the matching kind of action
   a ~15-minute pass kept only in bridge memory — the yellow
   "⚡ Đang tự cho phép" chip counts it down and revokes — and accept
   the typed phrase "đồng ý" as a button press (only when exactly one
   card is open — a bare "ok" never counts). If the bridge restarts
   mid-task, the chat says so instead of silently losing the pending
   work. Each turn also leaves an **↩ Hoàn tác** chip — the bridge
   snapshots writable folders into `workspace/.trash/checkpoints/`
   before the brain runs, so one click restores files the turn
   changed (file >50MB and past 500MB/turn aren't snapshotted; the
   20 most recent checkpoints are kept; a read-write folder outside
   `workspace/` over 5000 files/200MB is skipped whole — the chip
   shows "(một phần)" and the grant flow warns up front).
5. The agent asks: which tools do you use? What repetitive work eats
   your time? → drafts a plan → the learner approves it.
6. For each pain point it packages a **tool**: a new skill
   (`/command`) or an existing one + a tool folder
   `workspace/tool-XX-*/` containing **`walkthrough.json`** (the
   interactive product) and `guide.md` (the readable version). No
   slides, no exercises, no videos — the learner works, not studies.
7. `manifest.json` updates → refresh the portal → each tool shows a
   **▶ Use it now** button that opens the walkthrough modal: one step
   at a time, typed prompts send straight into the chat, permission/
   run waits advance on their own, result folders open in Finder. A
   coach-mark **spotlight** can light up the exact portal element to
   click. `guide.md` stays there as the printable recap.
8. Learn = do: run the walkthrough once with real work → next time
   just type the `/command` → when stuck, ask in the chat tab
   (`/huong-dan` = guide mode, step by step).

## Swapping the assistant's "brain" (brain.json)

The assistant isn't locked to one AI vendor — the brain is **any agent
CLI that speaks ACP** (JSON-RPC over stdin/stdout). `brain.json` at the
project root records the active brain: `cmd`+`args` = the command that
starts ACP mode (chat), `terminal` = the command for Terminal mode.
An optional `advisor {cmd, args, timeout}` field points at a second,
cheaper brain that reviews every gated action *before* the card is
shown — its verdict ("safe" / "worth_asking" / "block_suggestion" +
one-line reason) lands on the card so the learner knows what they're
approving. The advisor never blocks anything itself; if it's down or
unclear the card shows normally.

- Onboarding presets: **Devin** (`devin acp`), **Gemini**
  (`gemini --acp`), **OpenCode**, **Goose** — native ACP; **Codex** and
  **Claude Code** via the `npx -y @agentclientprotocol/codex-acp` /
  `claude-agent-acp` adapters (still need the underlying CLI logged in).
- Devin and Gemini install **from onboarding itself** — one button
  (`tools/install-brain.py` via `POST /api/install-brain`): Gemini gets
  a pinned sha256-verified portable Node into `DATA/node` + `npm i -g`
  (no admin, nothing system-wide), Devin via the official installer.
  Then one more button opens a real terminal for the OAuth sign-in.
- Switch in **onboarding** or the **⚙ Settings panel** (the dropdown
  only lists brains actually installed); other brains get a free-form
  command field in onboarding. The bridge restarts the agent
  immediately — no need to re-run `start`.
- Missing or crashed brain: chat reports a clear error instead of
  hanging, and retries the launch on the next send.

## For companies — fleet management & updates

The same binary runs standalone for individuals, but a company placing
`fleet.json` + `license.json` into `.devin/` turns every employee
machine into a **fleet member**: a push-only beacon
(`tools/beacon.py`) reports a sanitized snapshot every
15 minutes to a **collector** — counts and status only, never chat
content or file contents.

- **Collector** — `tools/collector.py` (self-host, 3 tiers: LAN /
  customer VPS / vendor-hosted) or `worker/` (Cloudflare Workers +
  D1 + R2, live at `troly.hieuspace.com/fleet/`). Pairing: shared
  `beacon_secret` → pending → admin approves → per-machine
  `machine_key` delivered at next pair (revocable; re-pairing an
  approved machine only flags it for key re-issue — knowing
  `beacon_secret` alone never hands out another machine's key).
  Scoped keys per layer: org `admin_key`, `telemetry.key` (outbound
  org-pings only — it ships in every customer config so it's assumed
  leaked), `vendor_read_key` (rollup-only) and `release_key` (release
  uploads), the latter two never shipped to customers.
- **Dashboard** — `collector-web/index.html`: login by account or
  admin key. Two admin roles on the hosted tier: **master** (vendor —
  creates orgs, issues licenses, manages accounts, rotates org
  secrets) and **company admin** (sees/approves only own org's
  machines, pushes packs). Machines can carry an editable employee
  **label** (`POST /api/machine/<id>/label`) and the whole seat list
  exports to CSV (`GET /api/seats/export`) for renewal reporting.
- **Unattended rollout** — `deploy/install.ps1 -Quiet [-NoSandbox]
  [-ForUser]` for GPO/Intune and `deploy/install.sh --quiet
  [--no-autostart]` for MDM run with zero prompts; the company kit can
  also provision the brain (`deploy/install-brain.ps1`, or a pack
  `brain` field that writes `brain.json` on not-yet-onboarded machines).
- **Distribution** — releases signed ed25519 (private key offline)
  flow vendor → collector → machines; the macOS `troly` binary is
  also Developer ID codesigned + notarized in CI
  (`scripts/sign-macos.sh` locally — cert in keychain,
  `scripts/entitlements.plist` for the PyInstaller-bundled Python), so
  Gatekeeper opens it without the right-click dance with stage + rollback; per-org
  **packs** (skills/workflows/rules) push company customization to
  every machine without touching code.
- **Skill handoff** — the dashboard shows each machine's skill count
  (beacon reports a metadata-only inventory). Admin clicks "Harvest
  skills" → the machine uploads `.devin/skills` to the org **skill
  bank** (only when explicitly requested — content never uploads on
  its own), and every machine — including the replacement hire's —
  pulls the merged bank down automatically.

Details: `docs/fleet.md`, `docs/distribution.md`, `docs/SECURITY.md`.

## Cloning a web page into the learner's own page

The `/clone-trang` skill (en: `/clone-page`): paste a link to a page
you like → the agent measures it live in your real browser (DOM,
computed styles, interaction states, route architecture) → rebuilds a
`.html` file identical in structure with your content in place.
Pipeline: measure → survey → tokens → build → compare → deliver, with
an automated compare loop (`scripts/clone-compare.py`: style-diff by
`data-cs-ref` + pixel-diff via `sips`, no Pillow needed).

- Multi-page site → one `.html` file with a hash router (`#/route` →
  `data-cs-page`); detail pages (posts/products…) get cloned from a
  `data-cs-template` mold so `/trang-moi` (en: `/new-page`) can spawn
  more when the learner writes new content.
- Results open in the `web/clone-view.html` viewer — the page fills the
  portal, click **Edit content** then click directly on text/images/
  buttons to edit in place (thanks to `data-cs-*` markers); **Save
  page** writes back to the source file and auto-creates a `.bak`.
- Measurements stay in `workspace/clone-work/<site-name>/` so later
  edits don't need re-measuring.

## Folder structure

```
ai-assistant/
├── AGENTS.md                  # "ELI10 teacher" persona + safety rules (applies to every session)
├── SETUP.md                   # install guide for learners (Windows)
├── brain.json                 # active brain — an ACP-speaking agent CLI (change in onboarding / ⚙ Settings, default devin; presets carry a display-only `quirks` note; optional `advisor` sub-brain)
├── start.bat / start.sh       # launcher: chat-bridge (7682) + ttyd via term-gate (7681) + ext-bridge (7684) + portal (8080) + open browser
├── tools/serve.py             # static portal server: dotfile block, Host check vs DNS rebinding, CSP on course pages, Range, keep-alive
├── tools/ext-bridge.py        # extension bridge: HTTP API for the agent + token-authed WS for the extension (7684); loop-gate counts repeated identical actions → "loop_detected", action `bind` re-checked against the card
├── tools/chat-bridge.py       # browser ↔ ACP brain bridge: long-poll, respond-gate, prompt lock + consent pipeline (org rules → standing rules → task grants → exec allowlist → card; typed-yes; 10' card TTL; advisor lane; consents.jsonl hash-chained audit); on Windows also spawns the brain under the restricted `troly-agent` user (CreateProcessWithLogonW + NTFS ACL — set up once via setup-agent-user.ps1, spawn via tools/agent_spawn.py ctypes); on macOS spawns under Seatbelt
├── tools/agent_spawn.py       # ctypes cross-user spawn for the Windows sandbox (CreateProcessWithLogonW + anonymous pipes + Job Object KILL_ON_JOB_CLOSE) + DPAPI credential read
├── tools/term-gate.*          # gate between ttyd and the brain — requires the connection code before exec (.sh/.ps1 — must be .ps1 on Windows since batch can't read argv safely)
├── tools/read-brain.py        # validated brain.json read (charset + deny-list) shared by start.bat + chat-terminal.py
├── tools/gen-sandbox.py       # generates .devin/agent.sb from permissions.json — macOS enforcement (re-validates each grant at profile build: path_sensitive + symlink-divergence + rw_grant_ok + deny entries)
├── tools/doctor.py            # read-only health checklist → GET /api/doctor (lang-aware vi/en, JSON) — incl. consent_chain hash-verify
├── tools/audit_verify.py      # offline verifier for consents.jsonl hash-chain (per-line breaks, tail-truncation via .head, --export JSON)
├── tools/plan_status.py       # plans/status.json — machine copy of plans/INDEX.md (--set/--rm/--check/list; ticked alongside INDEX marks)
├── tools/path_guard.py        # sensitive-path policy + permissions.json loading shared by chat-bridge (request/apply checks), gen-sandbox and apply-pack: path_sensitive, rw_grant_ok, special-path tokens (home/tmp/workspace/project-roots), access:deny entries, forward-compat unknown bucket — underscore name required so hyphenated scripts can import it
├── tools/cmd_deny.py          # interpreter/exec-helper deny-list (BRAIN_CMD_DENY + version regex + first_token/pattern_cmd_denied) + org-rule loader/linter for `.devin/rules/*.json` — shared by chat-bridge, apply-pack lint and exec_allowed
├── tools/launcher.py          # supervisor inside the packaged binary — builds ~/TroLyAI, spawns all processes
├── tools/chat-terminal.py     # ttyd launcher, light theme + large font (Terminal mode)
├── tools/beacon.py            # fleet beacon — push-only snapshot 15' → collector (fleet machines only)
├── tools/collector.py         # fleet collector: pairing/approve/revoke/repair, license check, dashboard, release+pack store
├── tools/update.py            # pull signed release: no-redirect → sha256 → ed25519 → stage → apply at boot + rollback
├── tools/apply-update.py      # apply staged update on the in-place portable lane (DATA==SRC — start.bat calls it before the bridge); --rollback restores backup-code-*
├── tools/apply-pack.py        # apply org pack — trust.tier is caller-scoped authority: agent/user tier may only carry skills (a pack writing rules/allowlist/brain is rejected whole); org tiers also get managed_only (quarantine user-installed skills → .devin/skills-off/, reversible) + rules_prepend_md; every applied skill stamped in .devin/skill-origins.json
├── scripts/make-license.py      # vendor: sign license.json (HMAC org|seats|expiry|issued)
├── scripts/sign-release.py      # vendor: sign release offline — uses tools/ed25519.py + tools/vendor-pubkey (private key never in repo)
├── scripts/sign-macos.sh + entitlements.plist  # macOS: codesign Developer ID (hardened runtime) + notarytool --wait + quarantine verify — CI gọi cùng bước, keychain profile troly-notary
├── tools/backup.py            # snapshot .devin/ + workspace/ before update/pack-apply
├── tools/content_guard.py     # UNTRUSTED-content wrapper (+ LLM special-token strip), injection detect, env allowlist scrub
├── tools/install-brain.py     # one-button brain install for auto:true presets (Gemini=portable Node, Devin=installer)
├── tools/ensure-deps.py        # private .venv in the data dir for skill deps (openpyxl, python-docx) — idempotent, runs at boot; on the portable lane it verifies the bundled site-packages instead
├── tools/skill_lint.py         # SKILL.md lint for bank-bound skills (strict new / advisory shipped)
├── tools/export-skills.sh      # release-side: bundle skill-packs → public troly-skills repo (one-way, Agent Skills registry)
├── tools/gom-file.py / nen-anh.py  # atomic helpers for workflow macros (/gom-file, /nen-anh via fs-op tool)
├── tools/render-video.py + scene-player.html + tts-vieneu.py  # dormant media pipeline (kept for later — the default tool flow doesn't use it)
├── scripts/build-win-portable.sh   # Windows portable zip: PSF-signed Python embeddable (pinned sha256) + vendored deps — runs on macOS, no Windows box needed
├── scripts/vmgate*.ps1            # dev tool: retire-ps1 gates on a Win11 VM (sandbox spawn + full start.bat boot)
├── scripts/secret-scan.py          # shared secret-scan gate for release zips (build-release.sh + build-win-portable.sh)
├── tests/test-*.py            # stdlib smoke tests: bridge endpoints, fleet lifecycle, worker 2-tier, packs sync, walkthrough schema, consent stack (standing/advisor/task-source/typed-yes/hash-chain/task-grants), org rules, trust tiers, habit, fs-op, checkpoint/undo, repeat-suggest, plan-status
├── worker/                    # port of collector.py → Cloudflare Workers + D1 + R2 (hosted tier, /fleet/)
├── collector-web/             # fleet dashboard: login (account or admin key) + role-based tabs
├── deploy/                    # company install kit: install.ps1/sh, DEPLOY.md, force-install.md, vendor-infra.md
├── packs/                     # per-org config packs (skills/workflows/rules — the "same codebase" differentiator)
├── intro/slides.html          # static intro deck (the intro section)
├── site/                      # landing page troly.hieuspace.com (deploy via gh-pages branch + CNAME; bump ?v=N on CSS change)
├── plans/                     # multi-phase work plans (executed and in-flight): INDEX.md human board + status.json machine copy (tools/plan_status.py)
├── web/                       # portal: index.html + app.js + styles.css + clone-view.html (clone editor)
├── scripts/clone-compare.py     # /clone-trang "compare" phase: style-diff + pixel-diff, no Pillow
├── templates/                 # walkthrough.json (16 step kinds) + lesson.md guide scaffold
│   │                          #   (+ exercise/video-script/slide-deck kept for the builders — unused by default)
├── tests/test-walkthrough.py  # validator: kinds/fields/{{var}}/cond/media exists/banned words — generator must run it
├── .devin/
│   ├── skills/                # active skills — copied from skill-packs by onboarding
│   ├── skills-off/            # quarantined user skills while a managed_only pack is active (moved back when it lifts)
│   ├── skill-origins.json     # skill provenance: pack:<org> / base / bank / agent / user
│   ├── rules/                 # company rules *.json — glob deny/ask enforced before every consent shortcut
│   ├── skill-packs/
│   │   ├── vi/                # Vietnamese skills (/phong-van /huong-dan /doc-zalo /clone-trang …)
│   │   ├── en/                # English skills (/interview /guide /read-zalo /clone-page …)
│   │   ├── community/         # curated community skills shipped in releases (merged add-only via /api/skills-sync)
│   │   ├── roles/             # role templates for the bot builder (<id>.json)
│   │   ├── skill-map.json     # vi↔en skill name mapping
│   │   └── recipes/           # <lang>.json + community.json — sidebar recipes written to manifest
│   └── agents/
│       ├── slide-builder.md   # subagent that builds slides.html — kept for later, not called by default
│       └── video-builder.md   # subagent: shooting script + video.mp4 — kept for later, not called by default
├── extension/                 # "Trợ Lý AI" MV3 extension — drives the real browser
└── workspace/                 # learner data: manifest/config/permissions/connections/learner.json (interview memory) + bots.json + workflows/ + standing.json ("don't ask again" rules) + .turn-state.json + .trash/ (incl. checkpoints/<turn>/ for ↩ Hoàn tác) + tasks/<slug>/ (multi-session work ledger) + clone-work/<site>/ (gitignored — local DOM refs)
```

## Design philosophy

- **Solve pain, don't teach theory.** Lessons are generated from what
  the learner says wastes their time — not a pre-canned syllabus.
- **ELI10.** Every concept gets an everyday analogy (terminal = chat
  window with the computer, skill = recipe book, approve = signing a
  permission slip). The rules live in `AGENTS.md`.
- **Works without skills — better with them.** Lessons teach both
  free-form asking and the "quick recipe" (`/nen-anh`…). When a learner
  repeats a request often, the agent is told to suggest packaging it as
  a new skill.
- **Safe by default.** The agent is the last line of defense: always
  announces before touching files, works on copies, blocks pasted
  secrets. Belt-and-suspenders on top: every bridge requires the
  connection code, Terminal mode asks for it again inside the shell
  (`term-gate`), and **every gated action funnels through one consent
  pipeline** in the bridge — company rules in `.devin/rules/` deny or
  force-ask first (org trumps everything), then *standing rules*
  auto-approve only the exact action the learner ticked "don't ask
  again" on (same host + same bound values, within the same money cap),
  then the exec allowlist — anything left gets a card. Cards only
  accept live pending requests with a loopback `Origin` — both the
  internal consent cards and the brain's own ACP permission cards (the
  agent can't self-approve: on macOS the "Allow" button lives in a
  native OS dialog the sandboxed agent can't fake or click). Every
  decision — button, typed "đồng ý", auto-pass, expiry — is appended
  to `.logs/consents.jsonl` with who decided, what, and which task
  `source` asked for it; each line is hash-chained
  (`seq` + `prev` = sha256 of the previous line, `.head` file detects
  tail-truncation — tamper-evident, verifiable offline with
  `tools/audit_verify.py`). "Delete lesson" moves the folder to
  `workspace/.trash/` so a misclick is recoverable; `permissions.json`
  also accepts `access:"deny"` entries that override every grant,
  course/clone pages run sandboxed to an opaque origin (can't read the connection code or frame the portal), and on macOS the
  brain runs inside a Seatbelt sandbox generated from
  `permissions.json` — write-allowlist (`workspace/` only) plus hard
  deny-write on the assistant's own code (`tools/`, `brain.json`,
  `.git/`…), so even a granted or hand-edited `read-write` on a parent
  folder can't plant code that runs outside the sandbox. On Windows
  the brain runs under the restricted `troly-agent` local user with
  equivalent NTFS ACLs (one-time admin setup via
  `tools/setup-agent-user.ps1` — without it the bridge falls back to
  policy-only and warns) — see `docs/SECURITY.md`.

## Onboarding a colleague

1. Send them **troly.hieuspace.com** — the download button points at
   the latest GitHub Release. On macOS it's just the single `troly`
   file; Windows uses `start.bat` per `SETUP.md` (from the
   `troly-<ver>-win-portable.zip` built by `scripts/build-win-portable.sh`
   — Python embeddable đã-ký-PSF đi kèm, không cần cài Python).
2. Done. The agent handles everything else with the learner.

**Updates:** the portal checks GitHub Releases on open — a new version
shows a banner linking to the download; the new `troly` file overwrites
code only, never touches `~/TroLyAI` (workspace, brain, secrets). Fleet
machines update over the collector channel instead: ed25519-signed
zips staged by `update.py` and applied at next boot with rollback. The
extension reports "outdated" in the top-right pill → update the app,
then remove + Load unpacked again; real auto-update only exists once
the extension ships to the Web Store.

## Future upgrades (notes)

- **Chat** mode speaks standard ACP so brains are swappable
  (`brain.json` — Gemini/Codex/Claude…); a later upgrade could be Devin
  Desktop/editor ACP replacing the whole embedded stack for a more
  "app-like" feel.
- **Devin Cloud** (app.devin.ai): a safe sandbox for beginners, at the
  cost of file uploads + cloud credits.
- `video-builder` currently guarantees `video-script.md` only — real
  Khan-style recording uses that script + OBS; auto-rendered MP4 needs
  headless Edge + ffmpeg + VieNeu-TTS (`tools/tts-vieneu.py`, local
  Apache-2.0 Vietnamese TTS — install `pip install vieneu` in a venv,
  pass `TTS_PY`/`TTS_VOICE` to `tools/render-video.py`; falls back to
  macOS `say` / Windows SAPI).
- Subagents cost extra credits — consider pinning a cheaper `model:` in
  `.devin/agents/*.md` to save money.
