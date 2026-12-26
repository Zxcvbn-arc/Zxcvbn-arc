"""Boss fight for a GitHub profile README. Attacks arrive as issues."""
import json, os, random, re, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE, ART, README = ROOT / "game/state.json", ROOT / "assets/boss.svg", ROOT / "README.md"
BOSSES = [("The Production Bug", "#ff6b6b"), ("NullPointer Hydra", "#5ef2c2"),
          ("Merge Conflict Kraken", "#7c80ff"), ("Memory Leak Slime", "#ffcc4d")]
# weapon: (display name, damage roll)
WEAPONS = {
    "debugger": ("Debugger", lambda rng: 12),
    "log": ("console.log", lambda rng: rng.randint(1, 25)),
    "revert": ("git revert", lambda rng: 30 if rng.random() < 0.5 else 0),
}

def max_hp(wave):
    return 100 + 50 * (wave - 1)

def resolve(state, issues, today, rng):
    """Apply open attack issues to state. Returns [(issue_number, reply)]."""
    replies = []
    for issue in sorted(issues, key=lambda i: i["number"]):
        number, title = issue["number"], issue["title"].strip()
        if not title.startswith("boss:attack:"):
            continue
        if number <= state["last_issue"]:
            replies.append((number, "This attack was already counted."))
            continue
        state["last_issue"] = number
        user = issue["author"]["login"]
        weapon = WEAPONS.get(title.split(":", 2)[2])
        if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", user) or not weapon:
            replies.append((number, "Unknown weapon or player, so nothing happened."))
            continue
        player = state["players"].setdefault(user, {"damage": 0, "kills": 0, "last": ""})
        if player["last"] == today:
            replies.append((number, "You already attacked today. Come back tomorrow (UTC)."))
            continue
        player["last"] = today
        name, roll = weapon
        damage = min(roll(rng), state["hp"])
        state["hp"] -= damage
        player["damage"] += damage
        boss = BOSSES[(state["wave"] - 1) % len(BOSSES)][0]
        line = f"@{user} used {name}: " + (f"-{damage} HP" if damage else "missed!")
        state["log"] = ([line] + state["log"])[:3]
        reply = f"**{line}**"
        if state["hp"] == 0:
            player["kills"] += 1
            state["wave"] += 1
            state["hp"] = max_hp(state["wave"])
            state["log"] = ([f"@{user} defeated {boss}!"] + state["log"])[:3]
            reply += f"\n\nYou landed the final blow on **{boss}**. A new boss appears."
        else:
            reply += f"\n\n{boss} has {state['hp']}/{max_hp(state['wave'])} HP left."
        replies.append((number, reply + "\n\nThe arena image can take a few minutes to refresh."))
    return replies

def render(state):
    name, color = BOSSES[(state["wave"] - 1) % len(BOSSES)]
    mono = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
    bug = ["..K..........K..", "...K........K...", "....KXXXXXXK....", "...XXXXXXXXXX...",
           "K..XWWXXXXWWX..K", ".KXXWEXXXXEWXXK.", "..XXXXXXXXXXXX..", "KKXXXEEEEEEXXXKK",
           "..XXXEWEWEWXXX..", ".KXXXXXXXXXXXXK.", "K..XXXXXXXXXX..K", "....XX....XX....",
           "...KK......KK..."]
    pal = {"X": color, "K": "#9aa0d0", "W": "#eef0ff", "E": "#0f1226"}
    art = "".join(f'<rect x="{40+i*13}" y="{52+j*13}" width="13" height="13" fill="{pal[c]}"/>'
                  for j, row in enumerate(bug) for i, c in enumerate(row) if c in pal)
    ratio = state["hp"] / max_hp(state["wave"])
    cells = "".join(f'<rect x="{300+i*28}" y="100" width="25" height="28" fill="{color if i < -(-ratio*20//1) else "#181c38"}"/>'
                    for i in range(20))
    log = state["log"] or ["The arena is quiet. Strike first."]
    lines = "".join(f'<text x="300" y="{190+k*27}" font-size="15" fill="{"#eef0ff" if not k else "#9aa0d0"}">{t}</text>'
                    for k, t in enumerate(log))
    ART.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="280" viewBox="0 0 900 280" role="img" '
        f'aria-label="{name}, wave {state["wave"]}, {state["hp"]} of {max_hp(state["wave"])} HP">'
        f'<style>text{{font-family:{mono}}}.b{{animation:s 1.4s steps(2) infinite}}@keyframes s{{50%{{transform:translate(4px,-6px)}}}}'
        f'@media (prefers-reduced-motion:reduce){{.b{{animation:none}}}}</style>'
        f'<rect width="900" height="280" rx="14" fill="#0f1226"/><g class="b">{art}</g>'
        f'<text x="300" y="52" font-size="28" font-weight="700" fill="#eef0ff">{name}</text>'
        f'<text x="300" y="82" font-size="15" fill="{color}">Wave {state["wave"]}</text>'
        f'<text x="857" y="82" font-size="15" text-anchor="end" fill="#eef0ff">HP {state["hp"]} / {max_hp(state["wave"])}</text>'
        f'{cells}<path d="M300 156H857" stroke="#363d70" stroke-width="2"/>{lines}</svg>')

def hall_of_fame(state):
    top = sorted(((u, p) for u, p in state["players"].items() if p["damage"]),
                 key=lambda x: (-x[1]["kills"], -x[1]["damage"]))[:5]
    if not top:
        return "_No heroes yet. Yours could be the first name here._"
    rows = [f"| {m} | [@{u}](https://github.com/{u}) | {p['damage']} | {p['kills']} |"
            for m, (u, p) in zip(["🥇", "🥈", "🥉", "4", "5"], top)]
    return "\n".join(["| Rank | Player | Damage | Bosses slain |", "|:-:|:--|--:|--:|"] + rows)

def save(state):
    STATE.write_text(json.dumps(state, indent=2) + "\n")
    render(state)
    block = f"<!-- HOF:START -->\n{hall_of_fame(state)}\n<!-- HOF:END -->"
    page = re.sub(r"<!-- HOF:START -->.*?<!-- HOF:END -->", lambda _: block,
                  README.read_text(encoding="utf-8"), flags=re.S)
    page = re.sub(r"assets/boss\.svg(\?v=\d+)?", f"assets/boss.svg?v={state['last_issue']}", page)
    README.write_text(page, encoding="utf-8")

def run(*cmd):
    return subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True).stdout

def main():
    state = json.loads(STATE.read_text())
    if "--render" in sys.argv:
        return save(state)
    issues = json.loads(run("gh", "issue", "list", "--state", "open", "--limit", "100",
                            "--json", "number,title,author"))
    replies = resolve(state, issues, datetime.now(timezone.utc).date().isoformat(), random.Random())
    if not replies:
        return
    save(state)
    run("git", "config", "user.name", "github-actions[bot]")
    run("git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    run("git", "add", "game/state.json", "assets/boss.svg", "README.md")
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode:
        run("git", "commit", "-m", "game: resolve boss attacks")
        for attempt in range(3):
            run("git", "pull", "--rebase")
            push = subprocess.run(["git", "push"], cwd=ROOT, capture_output=True, text=True)
            if push.returncode == 0:
                break
            print(push.stderr)
        else:
            sys.exit("git push failed 3 times")
    for number, reply in replies:
        run("gh", "issue", "close", str(number), "--comment", reply)

if __name__ == "__main__":
    main()
