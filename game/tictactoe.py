"""Tic-tac-toe on a GitHub profile.

A visitor clicks a square in the README -> opens an issue titled "ttt|move|<0-8>".
The GitHub Action runs this script, which plays their move, lets the bot answer,
rewrites the board inside README.md and reports the result back on the issue.

Usage:  python game/tictactoe.py "<issue title>" "<github username>"
Writes a short message to game/last_result.txt for the workflow to post as a comment.
"""
import json, random, re, sys, os
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "game", "state.json")
README = os.path.join(ROOT, "README.md")
RESULT = os.path.join(ROOT, "game", "last_result.txt")
REPO = os.environ.get("GITHUB_REPOSITORY", "Klraex3/Klraex3")

LINES = [(0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)]
PLAYER, BOT = "X", "O"
BOT_MISTAKE_CHANCE = 0.25   # 0 = unbeatable, higher = easier


def fresh():
    return {"board": [""] * 9, "moves": 0,
            "stats": {"player_wins": 0, "bot_wins": 0, "draws": 0, "games": 0},
            "hall_of_fame": [], "recent": []}


def load():
    if os.path.exists(STATE):
        with open(STATE) as f:
            return json.load(f)
    return fresh()


def winner(b):
    for a, c, d in LINES:
        if b[a] and b[a] == b[c] == b[d]:
            return b[a]
    return "draw" if all(b) else None


def minimax(b, turn):
    w = winner(b)
    if w == BOT: return 1, None
    if w == PLAYER: return -1, None
    if w == "draw": return 0, None
    best = (-2, None) if turn == BOT else (2, None)
    for i in range(9):
        if b[i]: continue
        b[i] = turn
        score, _ = minimax(b, PLAYER if turn == BOT else BOT)
        b[i] = ""
        if (turn == BOT and score > best[0]) or (turn == PLAYER and score < best[0]):
            best = (score, i)
    return best


def bot_move(b):
    empty = [i for i in range(9) if not b[i]]
    if random.random() < BOT_MISTAKE_CHANCE:
        return random.choice(empty)
    return minimax(b, BOT)[1]


def cell(b, i, playable):
    if b[i] == PLAYER: return "❌"
    if b[i] == BOT: return "⭕"
    if not playable: return "⬛"
    url = (f"https://github.com/{REPO}/issues/new?title=ttt%7Cmove%7C{i}"
           "&body=%F0%9F%8E%AE+Just+press+**Create**+and+wait+about+30+seconds+for+the+bot+to+reply.")
    return f'<a href="{url}">⬛</a>'


def render(s, status):
    b = s["board"]
    playable = winner(b) is None
    rows = []
    for r in range(3):
        rows.append("| " + " | ".join(cell(b, r * 3 + c, playable) for c in range(3)) + " |")
    st = s["stats"]
    recent = "\n".join(f"| {m['when']} | {'🤖 bot' if m['user']=='bot' else '@'+m['user']} | {m['what']} |" for m in s["recent"][:5]) or "| — | — | no moves yet, be the first! |"
    hof = " ".join(f"`@{u}`" for u in s["hall_of_fame"][:10]) or "_nobody has beaten the bot yet…_ 👀"
    new_game = f"https://github.com/{REPO}/issues/new?title=ttt%7Cnew&body=%F0%9F%94%84+Press+**Create**+to+reset+the+board."
    return f"""<div align="center">

**{status}**

| | | |
|:-:|:-:|:-:|
{chr(10).join(rows)}

🧑 You are **❌** &nbsp;·&nbsp; 🤖 Bot is **⭕** &nbsp;·&nbsp; [🔄 Start a new game]({new_game})

🏆 Humans **{st['player_wins']}** &nbsp;|&nbsp; 🤖 Bot **{st['bot_wins']}** &nbsp;|&nbsp; 🤝 Draws **{st['draws']}** &nbsp;|&nbsp; 🎮 Games **{st['games']}**

**Hall of Fame (beat the bot):** {hof}

<details><summary>📜 Recent moves</summary>

| When (UTC) | Player | Move |
|:-:|:-:|:-:|
{recent}

</details>
</div>"""


def write_readme(s, status):
    with open(README) as f:
        text = f.read()
    block = "<!-- TTT:START -->\n" + render(s, status) + "\n<!-- TTT:END -->"
    text = re.sub(r"<!-- TTT:START -->.*?<!-- TTT:END -->", lambda _: block, text, flags=re.S)
    with open(README, "w") as f:
        f.write(text)
    with open(STATE, "w") as f:
        json.dump(s, f, indent=2)


def log(s, user, what):
    s["recent"].insert(0, {"when": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"), "user": user, "what": what})
    s["recent"] = s["recent"][:20]


def finish(s, result, user):
    st = s["stats"]
    st["games"] += 1
    if result == PLAYER:
        st["player_wins"] += 1
        if user not in s["hall_of_fame"]:
            s["hall_of_fame"].insert(0, user)
        return f"🏆 @{user} WON! You beat the bot and joined the Hall of Fame. Click a square to start the next game."
    if result == BOT:
        st["bot_wins"] += 1
        return f"💀 GAME OVER: the bot won this round. @{user}, click any square to try again."
    st["draws"] += 1
    return "🤝 DRAW! Nobody wins. Click any square to start a rematch."


def main():
    title, user = sys.argv[1].strip(), sys.argv[2].strip()
    s = load()
    names = ["top-left", "top", "top-right", "left", "center", "right", "bottom-left", "bottom", "bottom-right"]

    if title == "ttt|new":
        keep = {k: s[k] for k in ("stats", "hall_of_fame", "recent")}
        s = fresh(); s.update(keep)
        log(s, user, "🔄 new game")
        write_readme(s, "🎮 NEW GAME: your move, click any square!")
        msg = "🔄 Board reset. Head back to the profile and make the first move!"
    else:
        m = re.fullmatch(r"ttt\|move\|([0-8])", title)
        if not m:
            msg = "🤔 That doesn't look like a valid move. Use the squares on the profile."
            open(RESULT, "w").write(msg); print(msg); return
        i = int(m.group(1))
        if winner(s["board"]):   # previous game finished: auto-start a new one
            keep = {k: s[k] for k in ("stats", "hall_of_fame", "recent")}
            s = fresh(); s.update(keep)
        if s["board"][i]:
            msg = f"🚫 Square {names[i]} is already taken. Pick an empty ⬛ one!"
            open(RESULT, "w").write(msg); print(msg); return

        s["board"][i] = PLAYER
        log(s, user, f"❌ {names[i]}")
        result = winner(s["board"])
        if not result:
            j = bot_move(s["board"])
            s["board"][j] = BOT
            log(s, "bot", f"⭕ {names[j]}")
            result = winner(s["board"])
            status = f"🤖 Bot played {names[j]}. Your turn!"
            msg = f"✅ You played **{names[i]}**, and the bot answered **{names[j]}**. Your move!"
        if result:
            msg = finish(s, result, user)
            status = msg.split(" Click")[0].split(", click")[0]
        write_readme(s, status)

    open(RESULT, "w").write(msg + f"\n\n👉 [Back to the game](https://github.com/{REPO.split('/')[0]})")
    print(msg)


if __name__ == "__main__":
    main()
