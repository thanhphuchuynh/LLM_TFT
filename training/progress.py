"""Progress for the retraining run.

Watch:          python3 progress.py
From a script:  from progress import update; update("teacher", 120, 4000, "optional note")
From training:  mlx_lm.lora ... --iters 1200 2>&1 | python3 progress.py train 1200
"""
import json, os, pathlib, re, sys, time

FILE = pathlib.Path(__file__).with_name("status.json")
STEPS = [("collect", "1 Collect games"), ("examples", "2 Build examples"), ("teacher", "3 Teacher answers"),
         ("train", "4 Train"), ("test", "5 Test old vs new")]

def load():
    return json.loads(FILE.read_text()) if FILE.exists() else {}

def update(step, done, total, note=""):
    s = load()
    now = time.time()
    s[step] = {"done": done, "total": total, "note": note, "time": now}
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, indent=1))
    os.replace(tmp, FILE)                      # swap whole file, so the viewer never reads half of one

def ago(sec):
    return f"{sec:.0f}s" if sec < 90 else f"{sec/60:.0f}m" if sec < 5400 else f"{sec/3600:.1f}h"

def line(label, e):
    if not e:
        return f"  {label:<20} {'░'*30}   --   waiting"
    frac = min(e["done"] / max(e["total"], 1), 1)
    bar = "█" * int(frac * 30)
    if frac == 1:
        state = "done"
    else:
        quiet = time.time() - e["time"]
        state = f"RUNNING (updated {ago(quiet)} ago)" if quiet < 300 else f"NO UPDATE for {ago(quiet)}: may have stopped"
    return f"  {label:<20} {bar:░<30} {int(frac*100):>3}%  {e['done']}/{e['total']}  {state}  {e['note']}"

def watch():
    try:
        while True:
            s = load()
            print("\033[2J\033[H\n  TFT coach retraining\n", *[line(l, s.get(k)) for k, l in STEPS],
                  "\n  Ctrl-C closes this view only; the work keeps running.", sep="\n", flush=True)
            time.sleep(1)
    except KeyboardInterrupt:
        print()

def pipe_training(total):
    """Echo mlx_lm's log and turn its step lines into progress."""
    loss = ""
    for text in sys.stdin:
        print(text, end="", flush=True)
        plain = re.sub(r"\x1b\[[0-9;]*m", "", text)      # log lines look like "  200    val 0.31 ..." or "  10    0.21 ..."
        m = re.match(r"\s*(\d+)\s+(val\s+)?(\d+\.\d+|nan|inf)\b", plain)
        if m:
            loss = f"{'val' if m[2] else 'train'} loss {m[3]}"
            update("train", int(m[1]), total, loss)

if __name__ == "__main__":
    pipe_training(int(sys.argv[2])) if sys.argv[1:2] == ["train"] else watch()
