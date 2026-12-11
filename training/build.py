"""data/raw/*.json -> data/train.jsonl, valid.jsonl, test.jsonl   (safe to stop and rerun)
Boards, carry, items and front line come from real games. Save/level/roll comes from the old model ("teacher")."""
import calendar, collections, glob, hashlib, json, random, re, sys, time
from progress import update

SINCE  = "2026-12-08"                       # change to the 19.2 release day later
COUNTS = {"train": 3000, "valid": 150, "test": 300}   # round plans, at most one per match
ECONOMY, HOLDER, AUGMENT = 800, 500, 400              # extra training examples to keep old skills
SYS  = "Bạn là huấn luyện viên TFT Set 19 cấp Thách Đấu, điều khiển tool tự chơi. Đọc trạng thái và chỉ trả lời đúng một object JSON theo yêu cầu."
SYSQ = "Bạn là chuyên gia TFT Set 19. Trả lời ngắn gọn, chính xác bằng tiếng Việt."
ASK  = ('Kế hoạch vòng chuẩn bị: tiết kiệm/lên cấp/roll, mua tướng nào trong shop, bán tướng nào ở hàng chờ, tướng nào vào sân (in), tướng nào ra hàng chờ (out), '
        'ai là carry, ghép đồ gì cho ai (items), ai đứng hàng trước (front). Nghĩ ngắn rồi trả JSON {"action": "save|level|roll", "buy": [], "sell": [], '
        '"in": [], "out": [], "carry": "", "items": {}, "front": []}.')
S, B, R, T, V, C, G, H = ("B.F. Sword", "Recurve Bow", "Needlessly Large Rod", "Tear Of The Goddess", "Chain Vest", "Negatron Cloak", "Sparring Gloves", "Giant's Belt")
RECIPE = {"Gargoyle Stoneplate": (V, C), "Jeweled Gauntlet": (R, G), "Spear of Shojin": (S, T), "Spirit Visage": (H, T), "Infinity Edge": (S, G), "Guinsoo's Rageblade": (B, R),
  "Warmog's Armor": (H, H), "Crownguard": (R, V), "Morellonomicon": (R, H), "Sterak's Gage": (S, H), "Last Whisper": (B, G), "Protector's Vow": (V, T), "Void Staff": (B, T),
  "Red Buff": (B, B), "Adaptive Helm": (C, T), "Giant Slayer": (S, B), "Hand Of Justice": (T, G), "Striker's Flail": (H, G), "Edge of Night": (S, V), "Rabadon's Deathcap": (R, R),
  "Blue Buff": (T, T), "Deathblade": (S, S), "Sunfire Cape": (V, H), "Titan's Resolve": (B, V), "Bloodthirster": (S, C), "Evenshroud": (H, C), "Hextech Gunblade": (S, R),
  "Nashor's Tooth": (H, B), "Kraken's Fury": (B, C), "Steadfast Heart": (V, G), "Ionic Spark": (C, R), "Archangel's Staff": (R, T), "Dragon's Claw": (C, C), "Bramble Vest": (V, V), "Quicksilver": (C, G)}
TANK = {"Gargoyle Stoneplate", "Spirit Visage", "Warmog's Armor", "Protector's Vow", "Sunfire Cape", "Evenshroud", "Steadfast Heart", "Dragon's Claw", "Bramble Vest", "Crownguard", "Ionic Spark"}
XP   = {4: 10, 5: 20, 6: 36, 7: 60, 8: 68, 9: 68}
ROUNDS = {5: ["2-5", "2-6", "3-1", "3-2"], 6: ["3-2", "3-3", "3-5", "3-6"], 7: ["4-1", "4-2", "4-3", "4-5"], 8: ["4-5", "4-6", "5-1", "5-2", "5-3", "5-5"], 9: ["5-1", "5-3", "5-5", "6-1", "6-2"], 10: ["6-1", "6-2", "6-3", "6-5"]}
BENCH = {"2": (4.6, 88), "3": (5.9, 76), "4": (7.3, 56), "5": (8.1, 38), "6": (8.8, 24)}   # rough; shown in the prompt

names = json.load(open("data/names.json", encoding="utf-8"))
COST = {}
for cid, n in names["champion"].items(): COST[n] = names["cost"][cid]
NORMAL = [n for n, c in COST.items() if c <= 5 and n != "Tibbers"]   # 7-cost and summoned units are never in a shop
fix = lambda x: names["item"].get(x, x).replace("Radiant ", "").replace("Hand of Justice", "Hand Of Justice")

def msg(system, user, think, reply, mid):
    reply = reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False)
    return {"match_id": mid, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user},
            {"role": "assistant", "content": f"<think>\n{think}\n</think>\n\n{reply}"}]}

def split_of(mid):                      # one match -> one split, so test games stay unseen
    h = int(hashlib.md5(mid.encode()).hexdigest(), 16) % 20
    return "test" if h == 0 else "valid" if h == 1 else "train"

def read_matches():
    since, out = calendar.timegm(time.strptime(SINCE, "%Y-%m-%d")) * 1000, []
    for path in sorted(glob.glob("data/raw/*.json")):
        m = json.load(open(path, encoding="utf-8")); i = m["info"]
        if i.get("queue_id") == 1100 and i.get("tft_set_number") == 19 and i["game_datetime"] >= since:
            out.append((m["metadata"]["match_id"], [p for p in i["participants"] if p["placement"] <= 4]))
    return out

def board(p):                           # best copy of each champion
    best = {}
    for u in p["units"]:
        n = names["champion"].get(u["character_id"])
        if n in NORMAL:
            x = {"n": n, "star": u.get("tier", 1), "items": [i for i in map(fix, u.get("itemNames", [])) if i in RECIPE]}
            if n not in best or len(x["items"]) > len(best[n]["items"]): best[n] = x
    return list(best.values())

def statistics(matches):                # training matches only, so nothing leaks from test
    use = collections.defaultdict(collections.Counter)
    for mid, ps in matches:
        if split_of(mid) == "train":
            for p in ps:
                for u in board(p): use[u["n"]].update(u["items"])
    front = {n for n, c in use.items() if sum(v for k, v in c.items() if k in TANK) > 0.5 * sum(c.values())}
    return use, front

def situation(level):
    rnd = random.choice(ROUNDS[level]); bl, bh = BENCH[rnd[0]]
    hp = max(3, min(100, int(random.gauss(bh, 16))))
    streak = f"{random.choice(['thắng', 'thua'])} {random.randint(1, 5)}"
    xp = f" (XP {random.randrange(0, XP[level], 2)}/{XP[level]})" if level in XP else ""
    return rnd, hp, streak, xp, random.randint(0, 70), round(bl + random.uniform(-.2, .2), 1), bh

def plan(p, mid, front):
    units = board(p)
    top = min(p["level"], 10, len(units))
    if top < 6: return None
    level = random.randint(6, top)
    traits = sorted([t for t in p["traits"] if t.get("tier_current", 0) > 0 and "UniqueTrait" not in t["name"]], key=lambda t: (-t["num_units"], t["name"]))
    target = sorted(units, key=lambda u: (-len(u["items"]), COST[u["n"]]))[:level]
    dps = [u for u in target if u["n"] not in front and len(u["items"]) >= 2]
    if not dps or not traits: return None
    rank = lambda u: (len(u["items"]), COST[u["n"]], u["star"], u["n"])
    carry = max(dps, key=rank)
    tanks = [u for u in target if u["n"] in front and len(u["items"]) >= 2]
    holders = [carry] + ([max(tanks, key=rank)] if tanks else [])
    # Comp name = main trait + priciest unit. It must NOT be built from the carry, or the prompt gives the answer away.
    comp = f'{names["trait"][traits[0]["name"]]} {max(target, key=lambda u: (COST[u["n"]], u["n"]))["n"]}'

    # Rewind: some target units wait on the bench or in the shop, wrong units take some places
    mix = target[:]; random.shuffle(mix)
    nb, ns = random.randint(0, 2), random.randint(0, 1)
    bench, shop_new, on = mix[:nb], mix[nb:nb + ns], mix[nb + ns:]
    wrong = random.sample([n for n in NORMAL if n not in {u["n"] for u in units}], 11)
    bad_on, bad_bench, filler = wrong[:random.randint(0, nb + ns)], wrong[3:3 + random.randint(0, 2)], wrong[5:]
    low = {u["n"]: (max(1, u["star"] - 1) if random.random() < .4 else u["star"]) for u in target}
    upgrade = [u["n"] for u in on if low[u["n"]] == 1 and COST[u["n"]] <= 3]
    upgrade = random.sample(upgrade, 1) if upgrade and random.random() < .4 else []
    buy = [u["n"] for u in shop_new] + upgrade
    shop = buy + filler[:5 - len(buy)]; random.shuffle(shop)

    loose, show = [], {}
    for u in on + bench:
        k = random.randint(0, len(u["items"])); show[u["n"]] = u["items"][:k]
        if u in holders:
            for i in u["items"][k:]: loose += RECIPE[i]
    random.shuffle(loose); loose = loose[:random.randint(0, 4)]
    text = lambda u: f'{u["n"]} {low[u["n"]]}★' + (f' [{", ".join(show[u["n"]])}]' if show[u["n"]] else "")
    rnd, hp, streak, xp, gold, bl, bh = situation(level)
    gold = max(gold, sum(COST[n] for n in buy))
    user = "\n".join([ASK,
        f"Vòng {rnd}. Level {level}{xp}, vàng {gold}, máu {hp}, ra sân tối đa {level}. Chuỗi: {streak}. Mốc top 4: level {bl}, máu {bh}.",
        f'Đội meta: {comp} ({", ".join(sorted(u["n"] for u in target))}).',
        f'Trên sàn: {", ".join(random.sample([text(u) for u in on] + [n + " 1★" for n in bad_on], len(on) + len(bad_on)))}.',
        f'Hàng chờ: {", ".join([text(u) for u in bench] + [n + " 1★" for n in bad_bench]) or "trống"}.',
        f'Đồ chờ: {", ".join(loose) or "trống"}.',
        f'Shop: {", ".join(f"{n} {COST[n]}v" for n in shop)}.',
        "Tộc/hệ: " + ", ".join(f'{names["trait"][t["name"]]} {t["num_units"]}' for t in traits) + "."])
    answer = {"buy": buy, "sell": bad_bench, "in": [u["n"] for u in bench + shop_new], "out": bad_on, "carry": carry["n"],
              "items": {u["n"]: u["items"] for u in holders}, "front": sorted(u["n"] for u in target if u["n"] in front)}
    return {"kind": "plan", "mid": mid, "user": user, "comp": comp, "answer": answer, "hp": hp, "bh": bh}

def economy():
    level = random.randint(5, 9)
    rnd, hp, streak, xp, gold, bl, bh = situation(level)
    user = (f"Vòng {rnd}. Level {level}{xp}, vàng {gold}, máu {hp}. Chuỗi: {streak}. Mốc người về top 4 ở vòng này: level {bl}, máu {bh}.\n"
            f"Đội: chưa rõ, carry chính chưa rõ.\nTộc/hệ: " + ", ".join(f"{t} {random.randint(1, 3)}" for t in random.sample(TRAITS, 4)) +
            f'.\nShop: {", ".join(random.sample(NORMAL, 5))}.\nChọn cho vòng chuẩn bị này: save (giữ vàng lấy lãi), level (mua XP), roll (đổi shop tìm tướng). '
            'Nghĩ ngắn rồi trả JSON: {"action": "save|level|roll"}')
    return {"kind": "economy", "mid": "economy", "user": user, "hp": hp, "bh": bh}
TRAITS = [v for k, v in names["trait"].items() if "UniqueTrait" not in k]

def holder(use):
    item = random.choice(sorted(RECIPE))
    rank = {n: [i for i, _ in c.most_common(8)].index(item) + 1 for n, c in use.items() if item in dict(c.most_common(8))}
    if len(rank) < 2: return None
    fit = random.sample(sorted(rank), min(len(rank), random.randint(1, 3)))
    others = random.sample([n for n in NORMAL if n not in rank], random.randint(2, 4))
    best = min(fit, key=lambda n: (rank[n], -COST[n], n))
    txt = [f"{n} ({COST[n]}v" + (f", món này top {rank[n]} của tướng)" if n in fit else ")") for n in random.sample(fit + others, len(fit + others))]
    return msg(SYS, f'Đồ cần lắp: {item}.\nTướng trên sân: {", ".join(txt)}.\nAi nên cầm? Nghĩ ngắn rồi trả JSON: {{"holder": "tên tướng"}}',
               f"{item} là món top {rank[best]} của {best}. → {best}.", {"holder": best}, "holder")

def clean(t): return re.sub(r"\s+", " ", re.sub(r"<[^>]+>|@[^@]+@", " ", t)).strip()

def augment():                          # the tiers are invented on purpose: the skill is READING the tier hints
    three, comp = random.sample(list(names["augment"].values()), 3), f"{random.choice(TRAITS)} {random.choice(NORMAL)}"
    tiers = [(random.choice("SABC"), random.choice("SABC") if random.random() < .3 else None) for _ in three]
    best = min(range(3), key=lambda i: (tiers[i][1] is None, "SABC".index(tiers[i][1] or tiers[i][0]), "SABC".index(tiers[i][0])))
    tag = [f"[MetaTFT: chung {g}" + (f", đội {d}]" if d else "]") for g, d in tiers]
    user = f'Vòng {random.choice(["2-1", "3-2", "4-2"])}. Đội hình đang theo: {comp}.\nLõi được chọn:\n' + "\n".join(
        f'{i+1}) {a["name"]} {tag[i]}: {clean(a["desc"])}' for i, a in enumerate(three)) + '\nChọn 1 lõi. Nghĩ ngắn rồi trả JSON: {"pick": 1|2|3}'
    g, d = tiers[best]
    think = f"Đội đang theo {comp}. " + " ".join(f'Lõi {i+1} {a["name"]} {tag[i]}.' for i, a in enumerate(three)) + \
            f" Ưu tiên hạng cho đúng đội hình, sau đó hạng chung. → lõi {best+1} (hạng {d + ' đội' if d else g + ' chung'})."
    return msg(SYS, user, think, {"pick": best + 1}, "augment")

def knowledge(use):
    out = [msg(SYSQ, f'Lõi {a["name"]} làm gì?', "", clean(a["desc"]), "ddragon") for a in names["augment"].values() if clean(a["desc"])]
    for n in NORMAL:
        out.append(msg(SYSQ, f"{n} giá bao nhiêu vàng?", "", f"{n} giá {COST[n]} vàng.", "ddragon"))
        if sum(use[n].values()) >= 100:
            out.append(msg(SYSQ, f"Build đồ cho {n} thế nào?", "", f'{n} nên cầm {", ".join(i for i, _ in use[n].most_common(3))}.', "stats"))
    return out

def teach(jobs):                        # old model decides save/level/roll; every answer is cached on disk
    from mlx_lm import load, stream_generate
    cache = {}
    try:
        for l in open("data/teacher.jsonl", encoding="utf-8"):
            try: k, v = json.loads(l); cache[k] = v
            except ValueError: pass     # half-written last line after a stop
    except FileNotFoundError: pass
    model, tok = load("Qwen/Qwen3-0.6B", adapter_path="LLM_TFT/lora")
    with open("data/teacher.jsonl", "a", encoding="utf-8") as f:
        for n, j in enumerate(jobs, 1):
            k = hashlib.md5(j["user"].encode()).hexdigest()
            if k not in cache:
                ids = tok.apply_chat_template([{"role": "system", "content": SYS}, {"role": "user", "content": j["user"]}], add_generation_prompt=True)
                text = ""
                for r in stream_generate(model, tok, ids, max_tokens=170):
                    text += r.text
                    if re.search(r"→ (save|level|roll)\.", text): break
                cache[k] = text; f.write("\n" + json.dumps([k, text], ensure_ascii=False)); f.flush()
            m = re.match(r"\s*<think>\s*(.*?→ (save|level|roll)\.)", cache[k], re.S)
            # drop answers that break the README's rule: spend when HP is dangerous
            j["ok"] = bool(m) and not (m[2] == "save" and j["hp"] < .65 * j["bh"])
            if j["ok"]: j["think"], j["action"] = m[1], m[2]
            if n % 5 == 0 or n == len(jobs): update("teacher", n, len(jobs))

def main():
    random.seed(0)
    update("examples", 0, 100, "reading matches")
    matches = read_matches(); use, front = statistics(matches)
    print(len(matches), "matches. Front line:", sorted(front))
    jobs, have = [], collections.Counter()
    random.shuffle(matches)
    for n, (mid, ps) in enumerate(matches, 1):
        s = split_of(mid)
        if have[s] < COUNTS[s] and ps:
            j = plan(random.choice(ps), mid, front)
            if j: j["split"] = s; jobs.append(j); have[s] += 1
        if n % 100 == 0: update("examples", n, len(matches))
    for i in range(ECONOMY): jobs.append({**economy(), "split": "valid" if i % 20 == 0 else "train"})
    rows = {"train": [x for x in (holder(use) for _ in range(HOLDER)) if x] + [augment() for _ in range(AUGMENT)] + knowledge(use), "valid": [], "test": []}
    update("examples", len(matches), len(matches)); print("plans", dict(have))
    if "--preview" in sys.argv:
        for j in jobs[:2]: print(j["user"], "\n=>", json.dumps(j["answer"], ensure_ascii=False), "\n")
        hit = [j["comp"].endswith(" " + j["answer"]["carry"]) for j in jobs if j["kind"] == "plan"]
        print("carry guessable from the comp name:", sum(hit) / len(hit))
        for x in rows["train"][::350]: print(x["messages"][1]["content"], "\n=>", x["messages"][2]["content"], "\n")
        return
    teach(jobs)
    for j in jobs:
        if not j["ok"]: continue
        if j["kind"] == "plan":
            x = msg(SYS, j["user"], f'{j["think"]} Theo {j["comp"]}, carry {j["answer"]["carry"]}.', {"action": j["action"], **j["answer"]}, j["mid"])
        else: x = msg(SYS, j["user"], j["think"], {"action": j["action"]}, j["mid"])
        rows[j["split"]].append(x)
    for s, data in rows.items():
        random.shuffle(data)
        with open(f"data/{s}.jsonl", "w", encoding="utf-8") as f:
            for x in data: f.write(json.dumps(x, ensure_ascii=False) + "\n")
        print(s, len(data))
    print("teacher answers kept:", sum(j["ok"] for j in jobs), "of", len(jobs), collections.Counter(j["action"] for j in jobs if j["ok"]))

if __name__ == "__main__": main()
