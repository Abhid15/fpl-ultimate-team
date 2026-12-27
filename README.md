<div align="center">

# ⚽ FPL Ultimate Team

### *Your 2026/27 Fantasy Premier League co-pilot*

<img src="https://img.shields.io/badge/Season-2026%2F27-37003C?style=for-the-badge&labelColor=1a0029" alt="2026/27"/>
<img src="https://img.shields.io/badge/Python-3.9+-00FF87?style=for-the-badge&logo=python&logoColor=37003C" alt="Python"/>
<img src="https://img.shields.io/badge/Optimizer-PuLP-7C3AED?style=for-the-badge" alt="PuLP"/>
<img src="https://img.shields.io/badge/Reports-Infographic-2563EB?style=for-the-badge" alt="Reports"/>

<br/>

```
╔══════════════════════════════════════════════════════════════╗
║  🟩🟩🟩🟩🟩🟩🟩  THE PITCH  🟩🟩🟩🟩🟩🟩🟩                      ║
║       ⚽  Screenshot in  →  Optimizer out  →  📊 HTML       ║
║              Transfers · Wildcard · Chips · Captain          ║
╚══════════════════════════════════════════════════════════════╝
```

**A Cursor skill + local Python tool** — no login, no web app, no spreadsheet hell.  
Just the official FPL API, a bit of maths, and a report you can actually read.

<br/>

[Quick start](#-quick-start) · [Chips](#-chips) · [Report preview](#-the-infographic-report) · [Skill docs](.cursor/skills/fpl-ultimate-team/README.md)

</div>

---

## 🎨 What you get

<table>
<tr>
<td width="50%" valign="top">

### 🧠 Cursor skill
Drop a **Pick Team screenshot**, paste your squad, or give a public **Team ID**.  
The agent runs the CLI and points you at the infographic — not a wall of text.

`.cursor/skills/fpl-ultimate-team/`

</td>
<td width="50%" valign="top">

### 🔢 Python optimizer
Integer programming over real FPL constraints: budget, club limits, formation, hits, selling prices.

`fpl-team-creator/`

</td>
</tr>
<tr>
<td valign="top">

### 📈 Infographic report
Transfer board · fund KPIs · fixture ticker · captain shortlist · pitch XI.

`fpl-team-creator/reports/latest.html`

</td>
<td valign="top">

### 🧪 Tested & tool-first
Pytest covers validation, CLI errors, mocked FPL HTTP, and the optimizer. Agent uses `--quiet-text` so chat stays short.

</td>
</tr>
</table>

---

## 🃏 Chips

<table>
<tr>
<td align="center"><b>🌪️ Wildcard</b><br/><sub>Rebuild the 15</sub></td>
<td align="center"><b>⚡ Free Hit</b><br/><sub>One-week squad</sub></td>
<td align="center"><b>🪑 Bench Boost</b><br/><sub>All 15 score</sub></td>
<td align="center"><b>👑 Triple Captain</b><br/><sub>3× armband</sub></td>
</tr>
</table>

> **Reminder:** First-half chips expire after **GW19**. One chip per gameweek. Hits are off unless you ask. `chips` compares Bench Boost, Triple Captain, Free Hit and Wildcard over the next gameweeks.

---

## 🚀 Quick start

```powershell
git clone https://github.com/Abhid15/fpl-ultimate-team.git
cd fpl-ultimate-team\fpl-team-creator
pip install -r requirements.txt
$env:PYTHONPATH = "src"
python -m fpl_team_creator refresh
```

Copy the example squad and make it yours (working file stays local):

```powershell
copy examples\squad.example.json examples\squad.working.json
# edit names, bank (£0.8m → bank: 8), free transfers, chips…
```

Run a recommendation:

```powershell
python -m fpl_team_creator recommend --squad examples/squad.working.json --mode transfers --horizon 5 --quiet-text
```

Then open **`reports/latest.html`** in your browser. 🍿

<details>
<summary><b>🪄 Or use the skill wrapper</b></summary>

```powershell
python ..\.cursor\skills\fpl-ultimate-team\scripts\run_cli.py recommend --squad examples/squad.working.json --mode wildcard --horizon 5 --quiet-text
```

</details>

---

## 📊 The infographic report

Every `recommend` run **rewrites** `reports/latest.html` with:

| Section | What it shows |
|:--|:--|
| 🟥🟩 **Transfer board** | OUT → IN pairs, xPts delta, expandable “why” |
| 💷 **Fund KPIs** | Bank before/after, squad value, hits |
| 📅 **Fixture ticker** | FDR colours + DGW badges for your clubs |
| 👑 **Captain shortlist** | GW1 xPts × P(start) — not horizon noise |
| ⚽ **Pitch + bench** | Formation, captain, autosub order |

Built with Bootstrap, Chart.js, ApexCharts, Font Awesome, and a suspicious amount of green.

---

## 🗂️ Repo map

```
fpl-ultimate-team/
├── 📄 README.md                 ← you are here
├── 🧠 .cursor/skills/fpl-ultimate-team/
│   ├── SKILL.md                 ← agent playbook
│   └── references/              ← rules, APIs, strategy
└── ⚙️ fpl-team-creator/
    ├── src/fpl_team_creator/    ← optimizer + HTML engine
    ├── examples/                ← squad.example.json
    ├── tests/                   ← pytest
    └── reports/latest.html      ← generated (gitignored)
```

---

## 🔐 Optional keys

Set in your **environment** only — never commit:

| Variable | For |
|:--|:--|
| `FIRECRAWL_API_KEY` | Refresh official FPL help / Scout pages |
| `API_FOOTBALL_KEY` | Injury overlay on availability |

See [`fpl-team-creator/.env.example`](fpl-team-creator/.env.example).

---

## ✅ Tests

```powershell
cd fpl-team-creator
$env:PYTHONPATH = "src"
python -m pytest tests/ -v
```

---

## 🏁 Modes

`transfers` · `wildcard` · `free_hit` · `bench_boost` · `triple_captain` · `fresh`

Profiles: `conservative` · `balanced` · `differential`

---

<div align="center">

### Good luck this gameweek. May your captain haul and your bench stay quiet. 🏆

<sub>MIT (personal use) · FPL data © Premier League · Not affiliated with FPL or the Premier League</sub>

<br/>

<img src="https://img.shields.io/badge/Made%20for-FPL%20managers-37003C?style=flat-square" alt="Made for FPL managers"/>
<img src="https://img.shields.io/badge/Status-Rank%20chasing-00FF87?style=flat-square&logoColor=37003C" alt="Rank chasing"/>

</div>
