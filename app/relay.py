"""Client of the rankings relay (relay/worker.js: Cloudflare Worker + D1, or relay/local_server.mjs on a PC).
Settings: relay_settings.json next to this file  {"url": "https://outlaws-rankings.<you>.workers.dev", "keys": {"<player>": "<secret key>"}}
The key is made the first time a player name is claimed (claim()) and stays on that PC. Finished games are sent with submit_game();
one that cannot be sent (offline, server down) waits in state/relay_outbox.jsonl and goes out the next time. Nothing here raises on a network error."""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
# (15 Dec) the ladder test (ladder_test.cmd): its own settings file and outbox, so the test server's names and keys never
# mix with the real ones (OUTLAWS_RELAY_URL points at the test server, OUTLAWS_RELAY_SETTINGS at its settings)
TEST = os.environ.get("OUTLAWS_RELAY_SETTINGS", "")
DEFAULT_URL = "https://outlaws-rankings.outlaws-bots.workers.dev"
SETTINGS = Path(TEST) if TEST else HERE / "relay_settings.json"
OUTBOX = HERE / "state" / ("relay_outbox_test.jsonl" if TEST else "relay_outbox.jsonl")
TIMEOUT = 8


def cfg():
    try:
        c = json.loads(SETTINGS.read_text())
    except (OSError, ValueError):
        c = {}
    c.setdefault("url", "")
    if not c["url"]:                    # (15 Dec: a friend's Companion has no settings file: the ladder's own server)
        c["url"] = DEFAULT_URL
    c.setdefault("keys", {})
    if os.environ.get("OUTLAWS_RELAY_URL"):
        c["url"] = os.environ["OUTLAWS_RELAY_URL"]
    return c


def configured():
    return bool(cfg()["url"])


def _save(c):
    SETTINGS.write_text(json.dumps(c, indent=1))


def _log(msg):
    """state/relay_log.txt: what the relay client did and why something failed (nothing here ever stops a game)."""
    try:
        f = HERE / "state" / "relay_log.txt"
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a", encoding="utf-8") as fh:
            fh.write(time.strftime("%H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def _call(method, path, body=None):
    """(status, json) ; (0, {"error": ...}) when the server cannot be reached."""
    url = cfg()["url"].rstrip("/") + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"content-type": "application/json", "user-agent": "outlaws-bots"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            r = json.loads(e.read().decode() or "{}")
        except ValueError:
            r = {"error": str(e)}
        _log(f"{method} {path} -> {e.code} {r.get('error', '')}")
        return e.code, r
    except (urllib.error.URLError, OSError, ValueError) as e:
        _log(f"{method} {path} failed: {e}")
        got = _curl(method, url, data)            # (18 Dec: a new player's PC kept failing to pick a Lobby name)
        return got if got else (0, {"error": str(e)})


def _curl(method, url, data):
    """the same call through Windows' own curl.exe (Windows' certificates and proxy settings: Python's own HTTPS fails on some
    PCs, e.g. behind antivirus web scanning), or None when that fails too"""
    if os.name != "nt": return None
    import subprocess, tempfile
    fd, tmp = tempfile.mkstemp(suffix=".json"); os.close(fd)
    try:
        cmd = ["curl.exe", "-s", "-X", method, "--max-time", str(TIMEOUT + 7), "-A", "outlaws-bots", "-H", "content-type: application/json",
               "-o", tmp, "-w", "%{http_code}", url]
        if data is not None:
            cmd[1:1] = ["--data-binary", "@-"]
        r = subprocess.run(cmd, input=data or b"", capture_output=True, creationflags=0x08000000)
        code = int((r.stdout or b"0").decode(errors="replace").strip() or 0)
        if r.returncode != 0 or not code:
            _log(f"curl.exe {method} {url.split('/', 3)[-1]}: exit {r.returncode} {r.stderr.decode(errors='replace')[:150]}")
            return None
        try: body = json.loads(Path(tmp).read_text(encoding="utf-8") or "{}")
        except ValueError: body = {"error": f"server answered {code}"}
        _log(f"curl.exe {method} {url.split('/', 3)[-1]} -> {code}")
        return code, body
    except (OSError, ValueError) as e:
        _log(f"curl.exe failed: {e}")
        return None
    finally:
        try: os.remove(tmp)
        except OSError: pass


def claim(player):
    """Claim a player name on the server and keep its secret key here. Returns (ok, message)."""
    c = cfg()
    if player in c["keys"]:
        return True, "already claimed on this PC"
    st, r = _call("POST", "/claim", {"player": player})
    if st == 200:
        c["keys"][player] = r["key"]
        _save(c)
        return True, "claimed"
    return False, r.get("error", f"server answered {st}")


def key_for(player):
    k = cfg()["keys"]
    return k.get(player) or next((v for n, v in k.items() if n.lower() == player.lower()), None)


def submit_game(game_id, player, character, map_key, started, ended, kills, deaths, suicides=0, ranked=False, kill_list=None, legacy_kills=0, mode="horde"):
    """Send one finished game (character = a key of xp.CHARACTERS). Queued in the outbox when it cannot be sent. Returns True when the server has it."""
    body = {"player": player, "id": game_id, "character": character, "map": map_key, "mode": mode, "kills": kills, "deaths": deaths,
            "suicides": suicides, "ranked": bool(ranked), "started": int(started), "ended": int(ended),
            "kill_list": kill_list or [], "legacy_kills": legacy_kills}
    if not configured():
        return False
    if not key_for(player):
        ok_, _msg = claim(player)                       # the first finished game under a name claims it on the server
        _log(f"claim {player}: {ok_} {_msg}")
        if not ok_ or not key_for(player):
            return False
    ok = _send(body)
    _log(f"game {game_id} ({player}, {character}, {map_key}, {len(kill_list or [])} kills): {'sent' if ok else 'not sent, queued'}")
    if not ok:
        try:
            OUTBOX.parent.mkdir(parents=True, exist_ok=True)
            with OUTBOX.open("a") as f:
                f.write(json.dumps(body) + "\n")
        except OSError:
            pass
    else:
        flush_outbox()
    return ok


def _send(body):
    k = key_for(body["player"])
    if not k:
        return False
    st, r = _call("POST", "/submit", dict(body, key=k))
    return st == 200 or (st == 400 and "numbers out of range" in str(r.get("error", "")))      # a game the server will never accept is dropped, not retried forever


def flush_outbox():
    """Send what is waiting in the outbox; keeps what still fails."""
    try:
        lines = [json.loads(x) for x in OUTBOX.read_text().splitlines() if x.strip()]
    except (OSError, ValueError):
        return 0
    left = [b for b in lines if not _send(b)]
    try:
        if left:
            OUTBOX.write_text("".join(json.dumps(b) + "\n" for b in left))
        else:
            OUTBOX.unlink()
    except OSError:
        pass
    return len(lines) - len(left)


def prestige(player, character):
    k = key_for(player)
    if not k:
        return False, "no key for this name on this PC (claim it first)"
    st, r = _call("POST", "/prestige", {"player": player, "key": k, "character": character})
    return st == 200, (r.get("status") if st == 200 else r.get("error", f"server answered {st}"))


def profile(player):
    """{character: {xp, level, prestige, to_next, can_prestige}} or None."""
    st, r = _call("GET", "/profile?player=" + urllib.parse.quote(player))
    return r.get("characters") if st == 200 else None


def leaderboard(map_key, limit=50):
    """Rows like ranked.leaderboard: [(rank, player, kills, deaths, kd, games, "")]; None when the relay is off or unreachable."""
    if not configured():
        return None
    st, r = _call("GET", f"/leaderboard?map={urllib.parse.quote(map_key)}&limit={int(limit)}")
    if st != 200 or not isinstance(r, list):
        return None
    return [(x["rank"], x["player"], x["kills"], x["deaths"], x["kd"], x["games"], "") for x in r]


def xp_board(character, limit=50):
    st, r = _call("GET", f"/xp?character={urllib.parse.quote(character)}&limit={int(limit)}")
    return r if st == 200 and isinstance(r, list) else None


# ---- the 1v1 ladder (14 Dec: relay/ladder.js) --------------------------------------------------------------------------------
def ladder():
    """the ladder as the server has it: {players, inactive, open, recent, log, maps, admins, rules, now}; None when unreachable"""
    if not configured():
        return None
    st, r = _call("GET", "/ladder")
    return r if st == 200 and isinstance(r, dict) else None


def _ladder_post(path, player, **body):
    """(ok, answer dict) for a ladder action under this PC's key for that name (the name is claimed first if it isn't yet)"""
    if not configured():
        return False, {"error": "the rankings server isn't set up on this PC (relay_settings.json)"}
    if not key_for(player):
        ok_, msg = claim(player)
        if not ok_:
            return False, {"error": f"couldn't claim the name {player}: {msg}"}
    st, r = _call("POST", path, dict(body, player=player, key=key_for(player)))
    _log(f"{path} {player} {body} -> {st} {r}")
    return st == 200, r


def ladder_join(player):
    return _ladder_post("/ladder/join", player)


def ladder_challenge(player, opponent, map_key):
    return _ladder_post("/ladder/challenge", player, opponent=opponent, map=map_key)


def ladder_respond(player, cid, accept):
    return _ladder_post("/ladder/respond", player, id=int(cid), accept=bool(accept))


def ladder_delay(player, cid, note=""):
    return _ladder_post("/ladder/delay", player, id=int(cid), note=note)


def ladder_report(player, cid, my_score, their_score, reached_limit, minutes):
    return _ladder_post("/ladder/report", player, id=int(cid), my_score=int(my_score), their_score=int(their_score),
                        reached_limit=bool(reached_limit), minutes=round(float(minutes), 1))


def ladder_admin(player, action, cid, **extra):
    return _ladder_post("/ladder/admin", player, action=action, id=int(cid), **extra)


def ladder_invite(player, cid, addrs=(), cancel=False):
    """(15 Dec) your game is up hosting ladder match cid at these addresses: the other player's launcher offers a Join button
    (cancel=True takes it back)"""
    return _ladder_post("/ladder/invite", player, id=int(cid), addrs=list(addrs), cancel=bool(cancel))


def ladder_player(name):
    """(15 Dec) a player's card: record, win %, the opponent played most, best and worst games (their score first), best rank;
    None when the server can't be reached"""
    if not configured():
        return None
    st, r = _call("GET", "/ladder/player?name=" + urllib.parse.quote(name))
    return r if st == 200 and isinstance(r, dict) else None


def ladder_proof(player, challenge_id, path):
    """(16 Dec) the score-screen picture of a ladder match (state/ladder_proof.jpg/.png) to the server: the admin and the
    moderators can look at it; players can't. (Not through _ladder_post: its log line would hold the whole picture.)"""
    import base64
    if not configured(): return False, {"error": "the rankings server isn't set up on this PC"}
    try: data = Path(path).read_bytes()
    except OSError as e: return False, {"error": str(e)}
    mime = "image/jpeg" if str(path).lower().endswith(".jpg") else "image/png"
    st, r = _call("POST", "/ladder/proof", {"player": player, "key": key_for(player), "id": challenge_id,
                                             "image": base64.b64encode(data).decode(), "mime": mime})
    _log(f"/ladder/proof {player} #{challenge_id} ({len(data) // 1024} KB) -> {st} {r}")
    return st == 200, r


def tourneys():
    """(16 Dec) tournaments: {now, tourneys: [the list], live: [every tournament being set up, open or running, in full]}; None
    when the server can't be reached"""
    if not configured(): return None
    st, r = _call("GET", "/tourney")
    return r if st == 200 and isinstance(r, dict) else None


def tourney_get(tid):
    """one tournament in full, or None"""
    if not configured(): return None
    st, r = _call("GET", f"/tourney/{int(tid)}")
    return (r or {}).get("tourney") if st == 200 else None


def tourney_post(path, player, **body):
    """(ok, answer) for /tourney/join, leave, team, invite, map, report and admin, under this PC's key for the name"""
    return _ladder_post(path, player, **body)


def tourney_proof(player, tid, match, game, path):
    """a tournament game's score-screen picture to the server (the admin and moderators see it)"""
    import base64
    if not configured(): return False, {"error": "the rankings server isn't set up on this PC"}
    try: data = Path(path).read_bytes()
    except OSError as e: return False, {"error": str(e)}
    mime = "image/jpeg" if str(path).lower().endswith(".jpg") else "image/png"
    st, r = _call("POST", "/tourney/proof", {"player": player, "key": key_for(player), "id": int(tid), "match": match, "game": int(game),
                                               "image": base64.b64encode(data).decode(), "mime": mime})
    _log(f"/tourney/proof {player} {tid}/{match}/{game} ({len(data) // 1024} KB) -> {st} {r}")
    return st == 200, r


def ladder_staff(player, action, **extra):
    """(15 Dec) the admin window: set_maps {maps}, remove / restore {name} and add_mod / remove_mod {name} (the last four the
    owner only)"""
    return _ladder_post("/ladder/staff", player, action=action, **extra)


def ladder_issue(player, text, about="", challenge_id=None):
    """(15 Dec) report a problem to the admin and moderators (a no-show ...); about: a player's name, challenge_id: your match"""
    body = {"text": text, "about": about}
    if challenge_id is not None:
        body["challenge_id"] = int(challenge_id)
    return _ladder_post("/ladder/issue", player, **body)


def ladder_my_issues(player):
    """your reports and the staff's answers"""
    return _ladder_post("/ladder/my_issues", player)


def ladder_veto(player, map_key):
    """(15 Dec) your map veto: nobody can challenge you on it ("" = none)"""
    return _ladder_post("/ladder/veto", player, map=map_key or "")


# ---- the Lobby (17 Dec, relay/lobby.js) ---------------------------------------------------------------------------------
def map_send(player, meta, data):
    """(23 Dec, the user) a map zip sent in for approval: (ok, answer). The zip is the body; the name, key and details go in
    headers (urlencoded JSON for the details)"""
    if not configured() or not key_for(player):
        return False, {"error": "no key for that name on this PC: open the Lobby once first"}
    url = cfg()["url"].rstrip("/") + "/maps/submit"
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "content-type": "application/zip", "user-agent": "outlaws-bots", "x-player": player, "x-key": key_for(player),
        "x-meta": urllib.parse.quote(json.dumps(meta))})
    try:
        with urllib.request.urlopen(req, timeout=1800) as r:
            return True, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try: r = json.loads(e.read().decode() or "{}")
        except ValueError: r = {"error": str(e)}
        _log(f"/maps/submit -> {e.code} {r.get('error', '')}")
        return False, r
    except (urllib.error.URLError, OSError, ValueError) as e:
        _log(f"/maps/submit failed: {e}")
        return False, {"error": f"couldn't reach the server: {e}"}


def map_zip(player, sub_id):
    """a waiting map's zip for the approver's "Try it": (bytes, None) or (None, why)"""
    if not configured() or not key_for(player): return None, "no key for that name on this PC"
    url = cfg()["url"].rstrip("/") + "/maps/get"
    req = urllib.request.Request(url, data=json.dumps({"player": player, "key": key_for(player), "id": sub_id}).encode(), method="POST",
                                 headers={"content-type": "application/json", "user-agent": "outlaws-bots"})
    try:
        with urllib.request.urlopen(req, timeout=1800) as r:
            return r.read(), None
    except urllib.error.HTTPError as e:
        try: why = json.loads(e.read().decode() or "{}").get("error", str(e))
        except ValueError: why = str(e)
        return None, why
    except (urllib.error.URLError, OSError) as e:
        return None, f"couldn't reach the server: {e}"


def lobby_name_free(name):
    """(True/False, message) is that name free to claim? (None when the server can't be reached)"""
    st, r = _call("GET", "/lobby/name?n=" + urllib.parse.quote(name))
    return (r.get("free") if st == 200 else None), r.get("error", "")


def lobby_post(path, player, **body):
    """(ok, answer) for a /lobby/... call under this PC's key for that name (never claims: the Lobby's name screen does that)"""
    if not configured() or not key_for(player):
        return False, {"error": "no key for that name on this PC"}
    st, r = _call("POST", path, dict(body, player=player, key=key_for(player)))
    if st != 200: _log(f"{path} {player} -> {st} {r}")
    return st == 200, r
