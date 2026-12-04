"""Run every email through a pipeline N times, save the results, score them.

python evals.py baseline|clearance|both [--runs N] [--emails A1,B2] [--model M]

Each run starts from fresh data, so emails don't affect each other. Results go
to results/<pipeline>-<time>.json; rescore them later with scoring.py.
"""
import argparse
import datetime as dt
import json
import pathlib
from concurrent.futures import ThreadPoolExecutor

import config
import scoring
from baseline_agent import run_baseline
from run_clearance import run_clearance

PIPELINES = {"baseline": run_baseline, "clearance": run_clearance}
RESULTS = pathlib.Path(__file__).parent / "results"


def run_pipeline(name, emails, runs, model, workers=8):
    jobs = [(email, n) for n in range(runs) for email in emails]

    def one(job):
        email, n = job
        return {**PIPELINES[name](email, model=model), "run": n}

    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(one, jobs))


def save(name, results):
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{name}-{dt.datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(results, indent=1, default=str))
    return path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pipeline", choices=[*PIPELINES, "both"])
    parser.add_argument("--runs", type=int, default=config.EVAL_RUNS)
    parser.add_argument("--emails", help="comma-separated ids, default all")
    parser.add_argument("--model", default=config.MODEL_FAST)
    args = parser.parse_args()

    emails = scoring.load_emails()
    if args.emails:
        emails = {i: emails[i] for i in args.emails.split(",")}
    names = list(PIPELINES) if args.pipeline == "both" else [args.pipeline]
    results = []
    for name in names:
        batch = run_pipeline(name, list(emails.values()), args.runs, args.model)
        print(f"{name}: {len(batch)} runs saved to {save(name, batch).relative_to(RESULTS.parent)}")
        results += batch
    scoring.report(results)


if __name__ == "__main__":
    main()
