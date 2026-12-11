# TFT coach retraining handover

2026-12-11 · Thanh Phuc

## Where it stands

The first retraining run of the LLM_TFT coach on patch 19.1 games is finished and tested. The new adapter beats the old 19.1 model on carry (0.56 vs 0.41) and items (0.51 vs 0.42) on 200 games neither model trained on. It is a practice run: it is not published, and the original adapter is unchanged.

- **Machine:** MacBook Pro M1 Pro, 16 GB, training with MLX on the GPU.
- **Session doing the work:** the Claude Code session "TFT coach model retraining", running in the tft folder on the Mac.
- **Open decision:** whether to run a second round to fix the model leveling too rarely.

## What was done

1. **Collect games:** `collect.py` pulled 4,521 matches from the Riot API, 4,450 of them ranked (queue 1100, Set 19).
2. **Build examples:** a rewritten `build.py` turned 3,000 games into practice questions. The carry is no longer given away in the prompt, the front line is filled from who holds tank items, and prompts match the README format.
3. **Teacher answers:** the 19.1 model wrote the save/level/roll answers (distillation), because final boards don't show those choices. 3,946 of 4,158 answers were kept.
4. **Train:** 1,200 LoRA steps, batch 8, 16 layers, learning rate 1e-4, starting from the 19.1 adapter. Val loss fell from 0.306 to 0.055, with no clear overfitting.
5. **Test:** both models answered the same 200 held-out questions.

| Score | Old 19.1 | New |
|---|---|---|
| Carry | 0.41 | 0.56 |
| Items | 0.42 | 0.51 |
| Save/level/roll | 1.00 | 0.96 |
| Sell, in, out, front line | 0.50 to 0.71 | 1.00 |

The 1.00 scores reflect the build script's own rules, not better TFT play. Save/level/roll favors the old model because it wrote those answers. The new model also stopped putting too many champions on the board: 0 of 200 answers, down from 29.

## Files on the Mac

Everything lives in the project folder, `./`. All paths below are relative to it. In this repo the scripts are in `training/`; to run them, copy them into the project folder that contains the `LLM_TFT/` clone.

| Path | What it is |
|---|---|
| `LLM_TFT/` | Clone of the GitHub repo; `LLM_TFT/lora` is the original 19.1 adapter, unchanged |
| `lora_new/` | The new adapter from this run, checkpoints every 200 steps |
| `.venv/` | Python and MLX for this project only |
| `data/raw/` | The 4,521 downloaded matches |
| `data/names.json` | Riot names (like `DA_19_Ahri`) to display names |
| `data/train.jsonl`, `valid.jsonl`, `test.jsonl` | 4,985 / 175 / 200 examples; no game is in more than one file |
| `data/teacher.jsonl` | The old model's save/level/roll answers |
| `data/answers_old.jsonl`, `answers_new.jsonl` | Both models' test answers |
| `collect.py`, `names.py`, `build.py`, `evaluate.py` | The pipeline scripts |
| `progress.py` | Live progress view for each step |
| `train.log` | Full training output |
| `review.py` + `state.txt` | Post-game review: describe a board in `state.txt`, then run `.venv/bin/python review.py` |

The Riot development key expires every 24 hours, so a new collection run needs a fresh key from the Riot developer portal.

## Known weak spots

- **Levels too rarely:** only 104 of 2,873 team-plan examples say `level`, and about 82% say `save`. In the test it got 3 of the 7 `level` answers right. Decide leveling yourself for now.
- **Invents facts:** it described the Aim High augment wrongly, even though the right text was in training. Look facts up in Riot's files instead of trusting the model.
- **No real augment data:** Riot's match data has no augments, so augment examples only practice reading tier hints that were made up.
- **Approximate inputs:** the HP and level benchmarks in prompts, and the item recipes, were written from memory.
- **Teacher mistakes carry over:** the old 19.1 training file and script are gone, so save/level/roll answers come from the old model, mistakes included.
- **Use after games only:** Riot doesn't allow tools that tell you what to do during a match, so `review.py` is for reviewing games after they end.

## Next steps

The session recommends one more round focused on leveling before publishing anything.

- [ ] Decide whether to run round 2
- [ ] Add more `level` examples to `build.py` so `level` isn't drowned out by `save`
- [ ] Retrain from `lora_new` and rerun `evaluate.py` on the same 200 test games
- [ ] Compare carry, items and the `level` hit rate against this run
- [ ] If round 2 is better, update the README with the patch and game dates, then upload the new adapter
- [ ] When patch 19.2 comes out, collect fresh games with a new Riot key and repeat steps 1 to 5

To pick up again, open the "TFT coach model retraining" session on the Mac, or start a new one in the tft folder and point it at this doc. Keep the Mac plugged in during training, and run `progress.py` to watch each step.
