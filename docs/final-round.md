# Final round: commands in order

Git Bash, from the repository folder. Steps (b) and (c) **call the models and cost money**; every other step makes no model call. Nothing here prints a key, an address or a model name.

## (a) Switch `.env.local` from the free key to the gateway key

Open `.env.local` in an editor; it is never committed. The gateway's settings use the same four names as the free key's:

- `LITELLM_BASE_URL`
- `LITELLM_API_KEY`
- `LITELLM_MODEL` (main tier)
- `LITELLM_MODEL_FAST` (fast tier)

1. Put `#` at the start of each of the four free-key lines.
2. Remove `#` from the start of each of the four gateway lines.
3. Keep `RUN_MODE=full` (or `auto`), and `MODEL_CALLS_PER_MINUTE` and `MODEL_MAX_CALLS_PER_RUN` at the values agreed for the gateway.

Check which names are set, without printing any value:

```sh
grep -E '^[A-Z_]+=' .env.local | cut -d= -f1
grep -cE '^LITELLM_API_KEY=' .env.local     # must print 1: exactly one key line is active
```

## (b) Check both tiers (model calls: three per tier)

```sh
".venv/Scripts/python" scripts/check_llm.py --tier main
".venv/Scripts/python" scripts/check_llm.py --tier fast
```

Each prints PASS or FAIL per check, with counts and timings only.

## (c) Record the sample run from a brief file (model calls: one full run)

The brief must be made up. The run goes through every stage to the report, in this process, on the gateway models. The script writes `data/sample-run.json` only when the run is complete: every stage answered, no revision round failed, the loop stopped and the report was built. The file is marked `"recorded": true`, model names become "main tier" and "fast tier", and a file that holds anything like a key or an address is refused.

```sh
".venv/Scripts/python" scripts/record_sample.py \
  --brief tests/fixtures/briefs/meridian-brief.txt \
  --client "Meridian Distribution Group" --country "United States" \
  --confirm-made-up
```

`--client` and `--country` are optional; without them they are read from the brief. `--out <file>` writes somewhere else. On a refusal it prints `refused: ...` and writes nothing; run it again.

## (d) Validate the recorded sample (no model calls)

```sh
".venv/Scripts/python" -m pytest tests/integration/test_sample_file.py tests/integration/test_sample.py -q
".venv/Scripts/python" scripts/secret_scan.py
```

The tests check:

- the shape: a complete recorded run with its report;
- no model name, only "main tier" and "fast tier";
- nothing that looks like a key or an address;
- a size under 2 MB;
- that the run replays stage by stage to the report.

Then commit `data/sample-run.json` on a branch.

## (e) Smoke check the live app (no model calls)

```sh
".venv/Scripts/python" scripts/smoke.py https://boardroom-twin.vercel.app
```

It must print `Smoke check passed ...`. A plain list of failures means something to fix before judging; for example, `STATE_SECRET` is not set on the server.

## (f) Save a run from the page as a test fixture (no model calls)

1. Finish a run on the page, live or replayed, up to the report.
2. On the report, press **Run data (JSON)**. The browser saves `boardroom-twin-run-<id>.json`, usually in Downloads.
3. Clean it into a fixture. This replaces model names with tier names and refuses anything that looks like a key or an address:

   ```sh
   ".venv/Scripts/python" scripts/record_sample.py ~/Downloads/boardroom-twin-run-<id>.json tests/fixtures/<short-name>.json
   ```

4. Check and commit it on a branch:

   ```sh
   ".venv/Scripts/python" scripts/secret_scan.py
   git add tests/fixtures/<short-name>.json
   ```
