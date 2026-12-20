# Prompt for Claude: set up my own Endural training dashboard

> **How to use this:** first make your own **private** copy of the starter pack: on https://github.com/Teaz711/endural-starter tap **Use this template → Create a new repository**, name it (for example `endural`) and choose **Private**. (Or make an empty private repository and Claude copies the files in, see Step 0.) Then start a Claude Code session on the web (claude.ai/code) with that repository attached, and paste everything below the line into the session.

---

You are going to set up **Endural** for me: a personal training and recovery dashboard built from **my own Garmin data**. A friend built it and gave me their code as a "starter pack" (no personal data in it). I want my page to look and work almost exactly like theirs, but with my data. **Reuse the starter-pack code as it is. Do not rewrite it from scratch** (it is over 16,000 lines, plus a 3D anatomy model that cannot be recreated by hand). Only change what this prompt asks for.

Work through the steps below in order. Tell me briefly what you're doing at each step, and stop to ask me whenever a step needs me.

## Ground rules (always)

1. **Never ask me to paste a password, API key or 2FA code into this chat.** Garmin credentials go only into GitHub's encrypted *Actions secrets*, which I add myself in GitHub's website. If a step needs one, tell me exactly where to click.
2. **The repository must stay private.** The daily sync commits my health data (sleep, HRV, heart rate, workouts with GPS maps) into it. Check that it's private before the first sync; if it isn't, stop and tell me how to change it.
3. **Read-only Garmin.** The sync only reads from Garmin. Never add code that writes to my Garmin account.
4. **My key is only for my data.** Garmin's Personal API key is for the key owner's own data. Never set this up so it reads anyone else's account.
5. Keep commits small and clear. Never commit tokens, `.garmin_tokens/` or `.tile_cache/` (the `.gitignore` already covers them).

## Step 0: Check the starter pack is here

The repository should contain:

```
.github/workflows/garmin-sync.yml   daily/hourly GitHub Action: sync Garmin, build the page, commit
.gitignore
README.md                           quick start for humans
PROMPT.md                           this prompt
docs/leg3d-data.js                  3D leg anatomy (BodyParts3D, CC BY-SA 2.1 JP)
docs/body3d-data.js                 3D whole-body anatomy (same source)
garmin-ai/sync_garmin.py            Garmin sync (Personal API key first, then email/password login)
garmin-ai/garmin_official.py        Garmin Personal API client
garmin-ai/build_dashboard.py        builds docs/index.html from garmin-ai/garmin/data.json
garmin-ai/rollstretch_page.py       Roll & Stretch page with the 3D anatomy viewer
garmin-ai/power_page.py             FTP & power card on the Fitness page (tests entered by hand)
garmin-ai/maps.py                   route maps for activities (OpenStreetMap tiles)
garmin-ai/demo_data.py              made-up demo athlete, for a preview without Garmin
garmin-ai/athlete_profile.json      my weight and height (fill in)
garmin-ai/requirements.txt
garmin-ai/leg3d/                    scripts that built the 3D data files (not needed to run)
```

If the repository is empty or files are missing, copy the starter pack in from the public repository https://github.com/Teaz711/endural-starter: `git clone` it into a temporary folder outside this repository, copy everything except its `.git` folder into this repository (including the hidden `.github` folder), commit and push. Don't copy its git history. If you can't reach it, stop and tell me; I can upload the files from the starter-pack zip instead.

Then install the dependencies (Python 3.11): `python3 -m pip install -r garmin-ai/requirements.txt`. If plain `pip` installs into a different Python, use `python3 -m pip`.

## Step 1: Preview with the demo athlete (no Garmin needed yet)

Run:

```
cd garmin-ai
python3 demo_data.py
ENDURAL_DEMO=1 python3 build_dashboard.py
```

This writes `docs/demo/index.html` (git-ignored) using a made-up athlete called Alex. Publish it as a **private** Claude artifact so I can see what I'm getting, with the two 3D files attached as supporting files (see Step 5 for the exact publish settings, but don't pin this one). Tell me it's only a preview.

## Step 2: Personalize

Ask me for:
- **Weight (kg) and height (cm)** → write them into `garmin-ai/athlete_profile.json` (`weight_kg`, `height_cm`). Weight drives the Fuel page's carb, protein and water targets.
- **Which pages I don't want.** Every page is on by default. To hide some, set an environment variable on the "Build dashboard" step of the workflow, e.g. `ENDURAL_HIDE_PAGES: "compare,connections"`. Page ids: `home, fitness, metrics, totals, calendar, season, activities, records, insights, fuel, rollstretch, recovery, coach, connections, compare`.
- **My time zone.** The workflow sets `TZ: Asia/Taipei` so each day's data follows a Taipei day. If I don't live in Taiwan, change it to my zone (e.g. `Asia/Tokyo`) in `.github/workflows/garmin-sync.yml`, and use the same `TZ=` when you build locally.
- My **language** isn't set in code: the page has a language picker in Settings (English, 繁體中文, 日本語, Español) and remembers the choice per device.

Commit these changes.

## Step 3: Connect my Garmin (I do the secret part)

Walk me through this, one step at a time, and wait for me to confirm each:

1. **Garmin Personal API key:** on the Garmin Connect **website** (not the phone app): **Settings → Personal API** → create a key, pick an expiry date, and copy it (it's shown only once).
2. In my GitHub repository: **Settings → Secrets and variables → Actions → New repository secret**, and add:
   - `GARMIN_API_KEY` = the Personal API key
   - `GARMIN_EMAIL` and `GARMIN_PASSWORD` = my Garmin login (the sync uses the official key first, and the login fills in what the key doesn't cover: sleep details, stress, training readiness and the daily summary)
3. **Settings → Actions → General → Workflow permissions → Read and write permissions → Save** (the workflow commits the synced data back).
4. If the repository has Actions disabled, enable them under the **Actions** tab.

## Step 4: First sync

1. Trigger the workflow **Garmin Sync** (`garmin-sync.yml`) on `main` with `days` = `60` to pull about two months of history. Use whatever GitHub access this session has (`gh api -X POST repos/<owner>/<repo>/actions/workflows/garmin-sync.yml/dispatches -f ref=main -f 'inputs[days]=60'`, or a GitHub tool). If you can't trigger it, tell me to press **Actions → Garmin Sync → Run workflow** myself.
2. Wait for the run to finish (poll `git fetch origin main` for a new commit named "Sync Garmin data", up to about 15 minutes for a long first sync).
3. If it fails, read the job log and explain the error plainly. **Never print secrets.** Common cases:
   - **Garmin asks for a 2FA code:** I run the workflow by hand with the `mfa_code` input filled in (the code from my email or Garmin app).
   - **401 from the Personal API:** the key is wrong or expired. I make a new one and update the secret.
   - **429 / too many requests:** wait an hour and retry with fewer `days`.
4. Pull, then check that `garmin-ai/garmin/data.json` and `docs/index.html` exist, and read `garmin-ai/garmin/api_status.json` (`official` and `login` should both be `"ok"`).

## Step 5: Publish my dashboard as a Claude artifact

Publish `docs/index.html` with the Artifact tool:
- **capabilities:** `{"sample": {"images": true}, "db": {}, "downloads": true}`
  - `sample`: the Coach chat, meal-photo estimates and AI plans (they use my own Claude)
  - `db`: keeps my food log, races, plans and notes across updates of the page
  - `downloads`: saving files the page makes
- **files:** `{"leg3d-data.js": "docs/leg3d-data.js", "body3d-data.js": "docs/body3d-data.js"}` (the 3D model loads these by their relative names; without them Roll & Stretch shows "couldn't load")
- **icon:** `chart`; title comes from the page ("Endural")
- Keep it **private** (only me). It's my health data.

Give me the link. On every later update, publish the same file to the **same artifact URL** and omit `capabilities` and `files` (they carry forward).

## Step 6: Refresh it every morning

Create a **scheduled task** that fires into this session once a day (ask me what time; morning, after I wake up, works best). Its stored prompt should be:

```
Scheduled dashboard refresh (no reply to me needed unless something is broken).
1. Trigger the GitHub workflow garmin-sync.yml on <owner>/<repo> (ref main, inputs {"days": "2"}), e.g. with
   gh api -X POST repos/<owner>/<repo>/actions/workflows/garmin-sync.yml/dispatches -f ref=main -f 'inputs[days]=2'
2. Wait (Bash until-loop on `git fetch origin main`, up to ~10 min) for a new "Sync Garmin data" commit newer than the one
   before you triggered; if none arrives, use whatever origin/main has.
3. git pull --rebase origin main, then push the working branch.
4. Republish docs/index.html to <my artifact URL> with the Artifact tool (same file_path and url, omit capabilities and files).
5. Check garmin-ai/garmin/api_status.json: if "official" or "login" is not "ok", tell me in one short line what stopped
   working. Otherwise end silently.
```

Fill in my real repository and artifact URL. Also tell me: whenever I type **"Sync"** in this session, run the same steps right away and give me a short summary of today's numbers (readiness, sleep, HRV, resting heart rate, Body Battery, latest sessions).

## Step 7: Check it's "almost identical"

Open the published page (or take one screenshot at phone width, 390×844, and one at iPad width, 1194×834) and confirm:

- **Look:** sky-blue background with soft "glass" cards, light and dark mode (follows the device), a floating bottom tab bar on iPhone (Home, Fitness, Activities, Fuel, More) and a sidebar on iPad/Mac.
- **Home:** today's training readiness ring with a one-line verdict, "why am I tired", what's driving today, snapshot tiles (sleep, HRV, resting HR, Body Battery, steps), and a weekly review.
- **Fitness:** fitness / fatigue / form chart, and an **FTP & power** card where I enter a 20-minute or ramp test by hand; plus Metrics, Totals, Calendar (with races and training phases) and Season.
- **Activities:** each workout with route map (loads when opened), heart rate and intensity explanation, and **Add a session** for workouts the watch missed. A session recorded twice (watch + an indoor-training app such as ROUVY or Zwift) is counted once; **Records** with bests and race-time predictions; **Insights**.
- **Fuel:** quick food log (search, recently added, and tap × to delete with an **Undo** bar) with a calorie budget from Garmin's burn, carb/protein/water targets, 7-day trend, history, food and sleep, race-day fueling, gut-training checklist, carb-load plan.
- **Roll & Stretch:** routines with a timer and a 3D body that shows the muscles being worked.
- **Recovery** (pain log), **Coach** (Claude chat about my data), **Connections**, **Compare**.
- **Settings:** language picker (EN / 繁中 / 日本語 / Español). Light/dark follows the device setting.
- No horizontal scrolling at phone width, no console errors (except a blocked CDN in a local test).

Fix anything broken by changing the existing code minimally, rebuild with `python3 garmin-ai/build_dashboard.py`, and republish.

## Notes on the code (for you, Claude)

- `build_dashboard.py` writes one self-contained HTML file. Its main HTML/CSS/JS template is a Python **f-string**, so literal `{` and `}` in CSS/JS inside it are doubled (`{{ }}`). The separate page modules (`rollstretch_page.py`, `power_page.py`) use plain strings with `__PLACEHOLDER__` replacement instead.
- Translations live in the `I18N` dict (`en`, `zh-Hant`, `ja`, `es`); `t(key, fallback)` emits `<span data-i18n>` that the page swaps in the browser. Generated sentences use `tz(en, zh)` and `bi(en_html, zh_html)`.
- Data comes from `garmin-ai/garmin/data.json` (`wellness` keyed by date with Garmin's raw responses; `activities` keyed by id). `summarize_wellness()` in `sync_garmin.py` turns one day's raw data into the numbers the page shows.
- Food logs live in the browser (`localStorage`) and in the artifact's `db` (`nutrition` collection), so they survive page updates.
- `build_dashboard.py` also imports two optional modules, `project_page.py` and `school_page.py`. They were my friend's personal school pages and are **not** in the pack; the builder skips them when the files are missing. Don't recreate them.
- Saves to the artifact `db` that fail show a small "couldn't save" notice (`window.__enduralSaveFailed`); deletions use `window.__enduralUndo(label, restore)`. Reuse these for anything new.
- Corner radii come from tokens on `:root` (`--r-xl`, `--r-card`, `--r-tile`, `--r-inner`, `--r-sm`). Use them rather than raw pixel values.
- Environment switches: `ENDURAL_HIDE_PAGES` (hide pages), `ENDURAL_FUEL_SLIDES` (optional link to a nutrition slide deck, empty by default), `ENDURAL_DEMO=1` (demo athlete preview).
- The guidance text on the Fuel page comes from an **adolescent triathlete** nutrition literature review. If I'm an adult, tell me, and we can adjust the wording later.
- Everything on the page is general training information, not medical advice. Keep it that way.

When everything works, give me: the dashboard link, the time of the daily refresh, and the list of secrets I set (names only).
