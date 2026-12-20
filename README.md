# Endural starter pack

A personal training and recovery dashboard built from **your own Garmin data**:
training readiness and why, sleep, HRV, fitness and fatigue, workouts with maps,
records, fueling, Roll & Stretch with a 3D body, a Claude coach, in English,
繁體中文, 日本語 and Español.

This pack is code only. It contains nobody's personal data.

## What you need

- A Garmin watch and a Garmin Connect account
- A GitHub account (free)
- Claude with **Claude Code on the web** (claude.ai/code), connected to GitHub

## Quick start

1. **Make your own private copy.** On https://github.com/Teaz711/endural-starter tap
   **Use this template → Create a new repository**. Name it (for example
   `endural`) and choose **Private**. Private matters: the sync will save your
   health data in it.
2. **Start a Claude Code session** on your new repository at claude.ai/code.
3. **Paste the whole of `PROMPT.md`** into the session. Claude does the rest and
   asks you when it needs you.

No "Use this template" button? Make an empty private repository instead and
paste `PROMPT.md` anyway: Claude copies the starter pack in from this page.

The sync workflow is switched off in this starter repository (it has no Garmin
account). It runs normally in your copy.

You add your Garmin key and login yourself, as GitHub **Actions secrets**
(Settings → Secrets and variables → Actions). Never paste them into a chat.

## Credits

3D anatomy: BodyParts3D, © The Database Center for Life Science, CC BY-SA 2.1 JP.
Route maps: © OpenStreetMap contributors.
