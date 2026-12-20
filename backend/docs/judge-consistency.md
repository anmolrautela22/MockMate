# Judge consistency checks

MockMate's rubric scores come from an LLM. To prove the judge is calibrated
rather than random, `app/golden.py` holds golden answers — strong, mid, and
weak spoken answers across all three modes — each with the score range a
fair judge should give it on every rubric item.

## Running the check

From `backend/`:

```bash
# Stub judge: deterministic heuristic, no network, no key. Runs in CI/tests.
python scripts/check_judge.py

# Live judge: the real Groq model through the real judge prompt.
# Needs GROQ_API_KEY in the environment (never commit it).
GROQ_API_KEY=... python scripts/check_judge.py --live
```

The stub run verifies the golden set, expected ranges, prompt construction,
and parsing pipeline, and that strong answers outscore weak ones. It does
not by itself prove the LLM judge is good.

The live run is the calibration evidence. Run it whenever the judge prompt
(`judge_prompt` in `app/llm.py`) or the model (`GROQ_LLM_MODEL`) changes.
If a golden answer scores outside its range, either the prompt/model drifted
or the range was wrong — investigate before shipping, and record which.

## Adding golden answers

Add cases to `GOLDEN_ANSWERS` in `app/golden.py` with honest expected ranges:
strong answers state a problem, explain a mechanism, and cite a concrete
number or example; weak answers are vague or tool-name-dropping. Keep ranges
tight enough to catch drift, wide enough for fair judge variance.
