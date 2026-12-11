# names.py: download TFT names from Data Dragon -> data/names.json
import json, pathlib, requests

version = requests.get("https://ddragon.leagueoflegends.com/api/versions.json").json()[0]
base = f"https://ddragon.leagueoflegends.com/cdn/{version}/data/en_US"
names = {"version": version, "champion": {}, "cost": {}, "item": {}, "augment": {}, "trait": {}}

for e in requests.get(f"{base}/tft-champion.json").json()["data"].values():
    names["champion"][e["id"]] = e["name"]
    names["cost"][e["id"]] = e.get("cost", 1)
for e in requests.get(f"{base}/tft-item.json").json()["data"].values():
    names["item"][e["id"]] = e["name"]
for e in requests.get(f"{base}/tft-augments.json").json()["data"].values():
    names["augment"][e["id"]] = {"name": e["name"], "desc": e.get("description") or e.get("desc", "")}
r = requests.get(f"{base}/tft-trait.json")
if r.ok:
    for e in r.json()["data"].values():
        names["trait"][e["id"]] = e["name"]

pathlib.Path("data").mkdir(exist_ok=True)
pathlib.Path("data/names.json").write_text(json.dumps(names, ensure_ascii=False, indent=1), encoding="utf-8")
print("Data Dragon", version, {k: len(v) for k, v in names.items() if isinstance(v, dict)})