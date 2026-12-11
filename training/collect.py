# collect.py: download recent ranked TFT matches from top VN2 players -> data/raw/*.json
import calendar, collections, json, os, pathlib, time
import requests

API_KEY     = os.environ["RIOT_API_KEY"]
PLATFORM    = "vn2"          # ladder data
REGION      = "sea"          # match data (VN2 is in SEA)
SINCE       = "2026-12-08"   # only games after this day (UTC). Change to the 19.2 release day later.
MAX_PLAYERS = 300            # how many top players to read
PER_PLAYER  = 50             # newest match IDs per player
OUT = pathlib.Path("data/raw"); OUT.mkdir(parents=True, exist_ok=True)

session = requests.Session()
session.headers["X-Riot-Token"] = API_KEY
calls = collections.deque()  # times of recent calls

def wait_for_slot():
    """Stay under 20 calls per 1 s and 100 calls per 120 s."""
    while True:
        now = time.time()
        while calls and now - calls[0] > 120:
            calls.popleft()
        last_1s = [t for t in calls if now - t < 1]
        if len(calls) >= 100:
            time.sleep(120 - (now - calls[0]) + 0.1)
        elif len(last_1s) >= 20:
            time.sleep(1 - (now - last_1s[0]) + 0.05)
        else:
            calls.append(now)
            return

def get(url, params=None):
    while True:
        wait_for_slot()
        r = session.get(url, params=params, timeout=30)
        if r.status_code == 429:                       # too many calls: wait as Riot asks
            time.sleep(int(r.headers.get("Retry-After", 10)))
            continue
        if r.status_code >= 500:                       # Riot server hiccup: try again
            time.sleep(5)
            continue
        r.raise_for_status()                           # 401/403 = key expired or wrong
        return r.json()

def top_players():
    puuids = []
    for tier in ["challenger", "grandmaster", "master"]:
        league = get(f"https://{PLATFORM}.api.riotgames.com/tft/league/v1/{tier}", {"queue": "RANKED_TFT"})
        entries = sorted(league["entries"], key=lambda e: -e["leaguePoints"])
        puuids += [e["puuid"] for e in entries]
        if len(puuids) >= MAX_PLAYERS:
            break
    return puuids[:MAX_PLAYERS]

def main():
    since = calendar.timegm(time.strptime(SINCE, "%Y-%m-%d"))   # epoch seconds, UTC
    players = top_players()
    match_ids = set()
    for i, puuid in enumerate(players, 1):
        ids = get(f"https://{REGION}.api.riotgames.com/tft/match/v1/matches/by-puuid/{puuid}/ids",
                  {"startTime": since, "count": PER_PLAYER})
        match_ids.update(ids)
        print(f"players {i}/{len(players)}  unique matches {len(match_ids)}")

    todo = [m for m in sorted(match_ids) if not (OUT / f"{m}.json").exists()]
    print(f"{len(todo)} matches to download")
    queues = collections.Counter()
    for j, mid in enumerate(todo, 1):
        match = get(f"https://{REGION}.api.riotgames.com/tft/match/v1/matches/{mid}")
        queues[(match["info"].get("queue_id"), match["info"].get("tft_set_number"))] += 1
        (OUT / f"{mid}.json").write_text(json.dumps(match, ensure_ascii=False), encoding="utf-8")
        if j % 50 == 0:
            print(f"{j}/{len(todo)} saved")
    print("(queue_id, set) counts:", queues)

if __name__ == "__main__":
    main()