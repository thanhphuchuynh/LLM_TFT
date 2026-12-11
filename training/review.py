"""Post-game review: describe a board in state.txt, then run  .venv/bin/python review.py"""
import os, pathlib
os.chdir(pathlib.Path(__file__).parent)
from build import ASK, SYS, names
from evaluate import parse, strings
from mlx_lm import load, generate

state = pathlib.Path("state.txt").read_text(encoding="utf-8").strip()
missing = [k for k in ("Vòng ", "Đội meta:", "Trên sàn:", "Hàng chờ:", "Đồ chờ:", "Shop:", "Tộc/hệ:") if not any(l.startswith(k) for l in state.splitlines())]
if missing: raise SystemExit(f"state.txt is missing these lines: {missing}")
model, tok = load("Qwen/Qwen3-0.6B", adapter_path="lora_new")
prompt = tok.apply_chat_template([{"role": "system", "content": SYS}, {"role": "user", "content": ASK + "\n" + state}], add_generation_prompt=True)
raw = generate(model, tok, prompt=prompt, max_tokens=350)
plan = parse(raw)
if plan is None: raise SystemExit("The model gave a broken answer:\n" + raw)
print("\nAction:     ", plan.get("action"))
for label, key in [("Buy", "buy"), ("Sell", "sell"), ("Put in", "in"), ("Take out", "out"), ("Front line", "front")]:
    print(f"{label + ':':<12}", ", ".join(strings(plan.get(key))) or "-")
print("Carry:      ", plan.get("carry"))
for unit, its in (plan.get("items") if isinstance(plan.get("items"), dict) else {}).items():
    print("Items:      ", unit, "->", ", ".join(strings(its)))
