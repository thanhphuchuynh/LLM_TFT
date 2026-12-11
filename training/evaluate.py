"""Ask old and new model the same unseen questions (data/test.jsonl), greedy, and score both.
   evaluate.py [limit]   answers are saved to data/answers_<model>.jsonl"""
import collections, json, re, sys
from progress import update

MODELS = {"old": "LLM_TFT/lora", "new": "lora_new"}
LISTS = ["buy", "sell", "in", "out", "front"]

def parse(text):
    m = re.search(r"\{.*\}", text.split("</think>")[-1], re.S)
    try: d = json.loads(m[0]) if m else None
    except ValueError: d = None
    return d if isinstance(d, dict) else None

def f1(a, b):
    a, b = set(a), set(b)
    return 1.0 if not a and not b else 2 * len(a & b) / (len(a) + len(b))

def strings(x): return [i for i in x if isinstance(i, str)] if isinstance(x, list) else []
def pairs(d): return {(u, i) for u, v in d.items() for i in strings(v)} if isinstance(d, dict) else set()

def score(pred, gold):                  # a broken answer scores 0 everywhere, so failing can't look good
    if pred is None: return dict.fromkeys(["valid_json", "action", "carry", "items", *LISTS], 0.0)
    return {"valid_json": 1.0, "action": float(pred.get("action") == gold["action"]), "carry": float(pred.get("carry") == gold["carry"]),
            "items": f1(pairs(pred.get("items")), pairs(gold["items"])), **{k: f1(strings(pred.get(k)), gold[k]) for k in LISTS}}

def main():
    from mlx_lm import load, generate
    tests = [json.loads(l)["messages"] for l in open("data/test.jsonl", encoding="utf-8")]
    if len(sys.argv) > 1: tests = tests[:int(sys.argv[1])]
    table = {}
    for m, (label, adapter) in enumerate(MODELS.items()):
        model, tok = load("Qwen/Qwen3-0.6B", adapter_path=adapter)
        got = collections.defaultdict(list)
        with open(f"data/answers_{label}.jsonl", "w", encoding="utf-8") as f:
            for n, t in enumerate(tests, 1):
                out = generate(model, tok, prompt=tok.apply_chat_template(t[:2], add_generation_prompt=True), max_tokens=350)
                for k, v in score(parse(out), parse(t[2]["content"])).items(): got[k].append(v)
                f.write(json.dumps({"user": t[1]["content"], "gold": t[2]["content"], "got": out}, ensure_ascii=False) + "\n")
                update("test", m * len(tests) + n, 2 * len(tests), f"{label} model")
        table[label] = {k: sum(v) / len(v) for k, v in got.items()}
    print(f"{len(tests)} unseen games\n{'score':<12}{'old':>8}{'new':>8}")
    for k in table["new"]: print(f"{k:<12}{table['old'][k]:>8.3f}{table['new'][k]:>8.3f}")

if __name__ == "__main__":
    g = {"action": "save", "carry": "A", "items": {"A": ["x", "y"]}, **{k: ["A", "B"] for k in LISTS}}
    assert set(score(g, g).values()) == {1.0} and set(score(None, g).values()) == {0.0}
    assert score({**g, "buy": ["A", "C"]}, g)["buy"] == .5 and score({"items": [], "buy": [[1]]}, g)["buy"] == 0
    main()
