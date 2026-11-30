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

## (c) Record up to 3 sample runs from brief files (model calls: one full run per sample)

Visitors choose from these on the start page. Each brief must be made up. Each run goes through every stage to the report, in this process, on the gateway models. The script writes `data/samples/<id>.json` and adds its entry to `data/samples/index.json` only when the run is complete: every stage answered, no revision round failed, the loop stopped and the report was built. The file is marked `"recorded": true`, model names become "main tier" and "fast tier", and a file that holds anything like a key or an address is refused. The card's client, country and verdict label are read from the recorded run; you give the id, the title and the one-line story.

The repo ships two placeholder samples (copies of earlier recorded runs). Remove them first, so the three new samples have room. Until a new one is recorded, the page falls back to `data/sample-run.json`:

```sh
rm -f data/samples/*.json
```

Then record one sample per brief:

```sh
".venv/Scripts/python" scripts/record_sample.py \
  --brief tests/fixtures/briefs/meridian-brief-ascii.txt \
  --id logistics-platform --title "Logistics platform modernisation" \
  --story "A distributor wants one platform for its distribution centres; the board weighs scope against time and cost." \
  --confirm-made-up

".venv/Scripts/python" scripts/record_sample.py \
  --brief tests/fixtures/briefs/brief-uk-retail.txt \
  --id returns-workflow --title "Returns and refunds workflow" \
  --story "An online retailer wants refunds in days, not weeks; the board tests the plan against its peak season and its budget." \
  --confirm-made-up

".venv/Scripts/python" scripts/record_sample.py \
  --brief tests/fixtures/briefs/brief-fr-transit.txt \
  --id complaints-portal --title "Passenger complaints portal" \
  --story "A transit authority wants one place for passenger complaints; the board presses on data protection and response times." \
  --confirm-made-up
```

The stories above are drafts. Read each run's report, then check that its story describes what the board actually pushed on. To change a title or story, record that id again with `--replace` (a new run), or edit its entry in `data/samples/index.json` by hand and run the checks in step (d).

The rules:

- `--id` is lower-case words joined by hyphens, up to 40 characters. `--id`, `--title` and `--story` go together. The title is up to 80 characters and the story one line of up to 200.
- At most 3 samples. A fourth id is refused; replace a listed one with `--id <listed id> --replace`.
- An id already listed is refused without `--replace`.
- These refusals come before any model call, so they cost nothing.
- `--client "<name>"` and `--country "<country>"` are optional; without them both are read from the brief.
- On a refusal it prints `refused: ...` and writes nothing; run it again.

A run downloaded from the page ("Run data (JSON)") can be recorded the same way with no model call:

```sh
".venv/Scripts/python" scripts/record_sample.py ~/Downloads/boardroom-twin-run-<id>.json \
  --id <id> --title "<title>" --story "<one line>" [--replace]
```

`data/sample-run.json` is still played when `data/samples/index.json` is missing. Without `--id`, the script writes there (or to `--out <file>`) as before.

## (d) Validate the recorded samples (no model calls)

```sh
".venv/Scripts/python" -m pytest tests/integration/test_samples.py tests/integration/test_sample_file.py tests/integration/test_sample.py tests/unit/test_hardcoding.py -q
".venv/Scripts/python" scripts/secret_scan.py
```

The tests check every sample in the index:

- the index's shape: at most 3 entries, unique ids, each file named `<id>.json`, no unlisted file in `data/samples`;
- the shape: a complete recorded run with its report;
- no model name, only "main tier" and "fast tier";
- nothing that looks like a key or an address;
- a size under 2 MB;
- that the run replays stage by stage to the report, with one replayed round per revision;
- that the card's client, country and verdict label are the run's own;
- that no sample's id, title or client is written into the app's code.

Then commit `data/samples/` on a branch.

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
