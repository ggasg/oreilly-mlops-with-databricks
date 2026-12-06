# Project gotchas

Non-obvious behaviors worth flagging in the book or remembering across sessions. Add new entries as they come up. Keep each one short: what happens, why it matters, where it bit us.

Overall rules (conventions, testing, dependencies) come first; chapter-specific gotchas follow, sorted by chapter.

## Conventions

### Record session feedback here

Whenever the user gives feedback or states a preference during a session (how to structure things, tools to use, conventions to follow), write it into this file as a rule so it survives across sessions. Do this as part of acting on the feedback, not only when asked.

### Say "Declarative Automation Bundles", not "Databricks Asset Bundles"

The product was renamed; the book and all repo docs use the new name (see README.md). In any prose, docs, or comments write "Declarative Automation Bundles" (or "bundles" on later mentions), never "Databricks Asset Bundles" or "DABs".

### Use `uv` for everything, including testing

Run all Python tooling through `uv`: `uv sync --extra dev` (or `--extra ci`) to set up, `uv run pytest` to test, `uv run <tool>` for anything else. Do not invoke `python`, `pip`, or `pytest` directly against the system or a hand-activated venv.

### On any code change, run tests and checks (and keep tests in sync with the SDK)

After every change to `src/` (or anything tests cover), run both before calling it done:

- Tests: `uv run --extra dev pytest tests/` — all must pass.
- Lint + format: `cd mlops && uv run pre-commit run --all-files`. Pre-commit owns ruff check + ruff-format (pinned in `.pre-commit-config.yaml`); it auto-fixes what it can and reports the rest. It must be run from `mlops/` (that is where the config resolves) and end clean. Line length stays within 90 (`[tool.ruff] line-length`).

When the change touches a Databricks/MLflow SDK call, **verify the API against the installed SDK version** (inspect signatures/enums/dataclass fields, e.g. `databricks-sdk` 0.102.0's `data_quality` API) and **update the tests to match** — a renamed param, moved module, or new required field (e.g. `Refresh` requires `object_type`/`object_id`) should be caught by a unit test, not at runtime. If no test covers the changed code, add one (mock `WorkspaceClient`; see [mlops/tests/test_monitoring.py](mlops/tests/test_monitoring.py) and [mlops/tests/test_serving.py](mlops/tests/test_serving.py)).

### Always `autospec=True` when patching an SDK or own callable

A bare `mocker.Mock()` / `mocker.patch(...)` accepts any attribute, method, and argument silently, so an SDK rename or signature change passes the test while breaking production — the opposite of what these tests are for. So **every `mocker.patch(...)` / `mocker.patch.object(...)` that targets a real callable (mlflow, databricks-sdk, sdv, dotenv, delta) or one of our own functions/methods MUST pass `autospec=True`.** It binds the mock to the installed signature, so drift fails the test. Two cases where autospec genuinely cannot apply, and the alternative that protects them instead:

- **`WorkspaceClient` / `SparkSession`** can't be autospec'd — their service attributes (`.serving_endpoints`, `.data_quality`, `.catalog`) are assigned dynamically in `__init__`, so `create_autospec(WorkspaceClient)` doesn't see them. Leave these as plain `mocker.Mock()` and rely on building requests from **real SDK dataclasses/enums** (`Refresh`, `Monitor`, `ServedEntityInput`, `RefreshTrigger`, ...) — those constructors validate field names at test time. See [mlops/tests/test_monitoring.py](mlops/tests/test_monitoring.py) / [mlops/tests/test_serving.py](mlops/tests/test_serving.py).
- **`mlflow.patch.dict`** and leaf return-value mocks aren't patches of a callable, so autospec is N/A.

**mlflow patch-target gotcha (cost real debugging time):** patch `mlflow.*` helpers at their **canonical path** (`mocker.patch("mlflow.sklearn.log_model", autospec=True)`), NOT via the module alias (`mocker.patch("hotel_booking.models.x.mlflow.sklearn.log_model", ...)`). mlflow lazy-loads its submodules, and resolving the alias path while patching one submodule (e.g. `mlflow.models.evaluate`) makes the loader rebuild a sibling submodule, **silently dropping an earlier patch** (`mlflow.sklearn.log_model` reverts to the real function and your test hits the real MLflow store). Names imported *directly into the module under test* (`from mlflow.models import infer_signature`, `MlflowClient`, `_mlflow_conda_env`) are the exception: those must be patched at the module-alias path (`f"{module}.infer_signature"`), because the direct import already bound the name. See [mlops/tests/test_lightgbm_model.py](mlops/tests/test_lightgbm_model.py) and [mlops/tests/test_pyfunc_wrapper.py](mlops/tests/test_pyfunc_wrapper.py).

### Respect the line length

Keep every line within the ruff `line-length` (90) set in [mlops/pyproject.toml](mlops/pyproject.toml). This applies to code, comments, and docstrings. Wrap or rephrase rather than letting a line run over.

### Ruff per-file ignores live in the file, not in `pyproject.toml`

Prefer a file-level `# ruff: noqa: ...` directive over a `[tool.ruff.lint.per-file-ignores]` entry, so the suppression sits next to the code it covers. The directive needs explicit rule codes, not a category prefix: use `# ruff: noqa: ANN001, ANN201, ANN202` (not `# ruff: noqa: ANN`), and keep it on its own line with no trailing comment. Test modules use exactly this to leave fixtures (`mocker`, `cfg`, ...) un-annotated.

Exceptions that get a *blanket* `# ruff: noqa` (no codes) because they are not lint-clean by design: every notebook (line 2, right under `# Databricks notebook source` — book code, not enforced), the Databricks job scripts that reach for the injected `dbutils` global (use `# ruff: noqa: F821` there), and the `mlops/typings/__builtins__.pyi` runtime stub. ruff-format still reformats notebooks, which is fine.

### Always quote bundle variable references in YAML

In Databricks Asset Bundle YAML (`databricks.yml` and everything under `resources/`), always wrap any value that is or contains a `${...}` substitution in double quotes — e.g. `pause_status: "${var.schedule_pause_status}"`, `- "${workspace.root_path}"`, `root_path: "/Shared/.bundle/${bundle.target}/${bundle.name}"`. Unquoted forms also work, but mixing them within a file (the preprocessing task unquoted, the train task quoted) reads as inconsistent in the book. Quote everywhere.

### Bundle edits: validate with `--strict` on every target, keep comments

Practices adopted from the Databricks `databricks-dabs` agent skill
(github.com/databricks/databricks-agent-skills):

- After any change to `databricks.yml` or `resources/`, run
  `databricks bundle validate --strict -t <target>` for `dev`, `acc` and `prd`.
  `--strict` turns warnings into errors, so it catches what a plain `validate` only
  prints. Use `-o json 2>/dev/null` to check resolved values. Don't deploy to find
  config errors.
- Edit bundle YAML in place: keep existing comments and structure, don't reformat
  or reorder files you only touch partly.
- Name resource files `<name>.<resource_type>.yml` with exactly one resource per
  file (the CLI recommends a single job per `.job.yml`): `ml_pipeline.job.yml`,
  `ml_monitoring.job.yml`, `mae.alert.yml` in `mlops/resources/`, and one file per
  notebook test job in `mlops/resources/testing/` (e.g.
  `chapter2_preprocess_data.job.yml`, `all_notebooks_sequential.job.yml`). Use `_`
  instead of `.` in `<name>`. `include` lists `resources/*.yml` and
  `resources/testing/*.yml`; a bare `resources/*` fails once a subfolder exists
  (include entries must be YAML/JSON files). Files in `resources/testing/` reach
  notebooks with `../../notebooks/`. File names never change resource keys, so
  renaming or moving a file doesn't affect deployed resources.
- Parameterize anything that differs per target (catalog, schema, warehouse) with a
  bundle variable instead of a literal (see the next sections).
- Relative paths resolve from the file they appear in: `../` from `resources/`,
  `./` from `databricks.yml`.
- CD (`.github/workflows/cd_mlops.yml`) runs the same strict validate before each
  `acc`/`prd` deploy, with the same CLI version as local (1.30.0). Both mlops
  workflows run from `mlops/` (`defaults.run.working-directory`); the bundle and
  `pyproject.toml` are not at the repo root. CI has no Databricks credentials, so it
  cannot validate the bundle.
- `prd` sets `lifecycle.prevent_destroy: true` on its scheduled resources
  (`ml-pipeline`, `hotel-booking-monitor-update`, `my_alert`) through target-level
  `resources:` overrides. `bundle destroy -t prd` and destroy-then-recreate deploys
  fail for them; it does not stop deletion from the UI or API. To tear prd down on
  purpose, remove the flag first.

### Attribute every job's cost: usage policy for serverless, tag for classic compute

Cost attribution must reach `system.billing.usage.custom_tags` on every job. Two cases, because the two compete:

- **Serverless jobs** carry `budget_policy_id: "${var.usage_policy_id}"` (a job-level field), NOT a `tags:` block. The usage policy injects its own tags into the billing rows. In `mlops/` every job is serverless and carries it (see [mlops/resources/ml_pipeline.job.yml](mlops/resources/ml_pipeline.job.yml), [mlops/resources/ml_monitoring.job.yml](mlops/resources/ml_monitoring.job.yml)). **A usage policy is ALWAYS applied to a serverless resource, even when you do not pass one**: if none is set, Databricks auto-assigns the first policy in alphabetical order, and that policy's tags land on your usage. So tagging a serverless job with `project` alone does NOT work, the (auto-applied) policy's `project` tag still wins on the key collision and your tag is silently dropped. The only reliable control is to assign the right policy explicitly; do not also add a same-key `project` tag to a policy-covered resource (it will be ignored). This is confirmed behavior, easy to miss because the job still "has a tag" in the YAML.
- **Classic-compute jobs** can't take a usage policy, so they keep an explicit `tags:` block with key `project` (e.g. `project: "hotel-booking"`). `mlops/` has none since the move to Free Edition (the monitoring job used to be the one; its old job cluster is left commented out in `ml_monitoring.job.yml`). When you convert a job between classic and serverless, swap `tags:` and `budget_policy_id` along with the compute.
- **SQL warehouses** keep `custom_tags` (key `project`) if the bundle creates one, because serverless SQL warehouses did not support a usage policy at the time of writing. The bundle currently creates none: [mlops/resources/mae.alert.yml](mlops/resources/mae.alert.yml) runs on an existing warehouse given by `${var.warehouse_id}` (its `sql_warehouses` block is commented out for Free Edition).

`usage_policy_id` is defined once as a bundle variable in each `databricks.yml` (default matches `project_config.yml`), so the policy id lives in one place per project.

### One serverless environment for every job: `var.shared_serverless_env`

Every job in `mlops/` declares `environments: [{environment_key: default, spec: "${var.shared_serverless_env}"}]`. The spec (environment version + dependencies) lives once, as a complex variable in [mlops/databricks.yml](mlops/databricks.yml). Do not write an inline `spec:` in a resource file, and do not re-list package pins there: the only dependency is the project wheel, which pins its own dependencies through `pyproject.toml`. To bump the serverless environment version or a package, change `databricks.yml` or `pyproject.toml`, never a job.

- **Path gotcha:** relative paths in a variable default resolve against the file that defines the variable, not the resource that uses it. So the variable says `dist/*.whl` (relative to `databricks.yml`), while an inline spec under `resources/` would say `../dist/*.whl`. Both resolve to `./dist/*.whl`. Check with `databricks bundle validate -t <target> -o json`.
- Bundle-level settings that differ per environment or user (`catalog`, `schema`, `warehouse_id`, `alert_email`, `usage_policy_id`) are bundle variables too, not literals in `resources/`. `catalog` is set per target (`mlops_dev` default, `mlops_acc`, `mlops_prd`) and must match `project_config.yml`, which the job code reads; the alert query uses `${var.catalog}.${var.schema}`.

### Databricks Free Edition: serverless only

The `mlops/` bundle targets a Databricks Free Edition workspace (AWS host, all three targets `dev`/`acc`/`prd` in the same workspace, separated by root path and catalog). Free Edition has no classic compute, so no `job_clusters`, no `libraries: whl` on tasks (use the shared environment above), and the bundle does not create its own SQL warehouse. Each target's catalog (`mlops_dev`, `mlops_acc`, `mlops_prd`) must exist before the first run. `prd` unpauses the schedules, so a CD deploy to `prd` starts the weekly pipeline and the daily monitor and alert.

### `dev` naming convention: shared folder per area / bundle / developer / branch

The `dev` target in [mlops/databricks.yml](mlops/databricks.yml) deploys every developer's work into one shared tree, so all developers can browse it and several features of the same pipeline can be deployed side by side:

- **Folder:** `/Workspace/Shared/<area>/<bundle>/<user>/<branch_tag>` (wheel under `artifacts/`, bundle state under `state/`). The target name is deliberately not in the path or the names: only `dev` deploys under `/Workspace/Shared/<area>/`, `acc`/`prd` live in the deployer's home.
- **Resource names:** `presets.name_prefix` = `[<area>_<bundle>_<user>_<branch_tag>]_`, no whitespace anywhere (e.g. `[hospitality_hotel-booking_gastonguitart_feat_naming-conv]_hotel-booking-ml-pipeline`).
- **`branch_tag`** is the git branch with `/` replaced by `_` (`feat/naming-conv` -> `feat_naming-conv`), so the branch is one folder level, not two. Bundle YAML has no string functions, so it is a bundle variable with no default. The bundle's `experimental.scripts.preinit` runs [mlops/scripts/set_branch_tag.py](mlops/scripts/set_branch_tag.py) (stdlib only, `python3`) before every `bundle` command, before variables are read, and the script writes the value to `mlops/.databricks/bundle/dev/variable-overrides.json` (keeping other keys). So every validate/deploy/run, from the terminal or the VS Code extension, uses the checked-out branch: no setup, no hook, nothing to remember, and branch renames are covered. This replaced a pre-commit `post-checkout` hook, which needed a per-clone install and missed `git branch -m`; a clone that still has it installed can drop it with `uv run pre-commit uninstall --hook-type post-checkout` (from the repo root, with `--project mlops`). On a detached HEAD (CD) the script changes nothing, and `acc`/`prd` set `branch_tag` themselves. Do not export `BUNDLE_VAR_branch_tag` or pass `--var branch_tag=...`: both take precedence over the file. A stale export once made `bundle summary` show an old branch folder, so the script now stops the bundle command when `BUNDLE_VAR_branch_tag` differs from the current branch (fix: `unset BUNDLE_VAR_branch_tag`); a `--var` flag can't be detected. Verified: a stale value in the file, a missing file and running from a subfolder all resolve to the current branch, and `validate -o json` output stays clean (the script's print goes to stderr).
- **Tags on every job:** `area`, `git_branch` (the real branch, slash included), `git_commit`, plus `dev: <user>` from development mode. The `branch` / `git_sha` variables are also set from git in `dev`, so MLflow runs and model versions carry the real branch.
- **Permissions:** `group_name: users` gets `CAN_MANAGE`. `/Workspace/Shared` is writable by everyone regardless; the CLI warns unless this is stated explicitly.
- `area` is a bundle variable (business area, default `hospitality`). `<bundle>` is `bundle.name`, which is the project name (`hotel-booking`), never the repo name. Commit and user come from `${bundle.git.commit}` and `${workspace.current_user.short_name}`.
- `mode: development` requires the user name somewhere in both `root_path` and `name_prefix` (validation error otherwise); its position is free. User comes before branch by choice: feature branches here are personal (one developer per branch, not shared), so each developer gets one folder holding all of their branch deployments. Keep path and name prefix in the same order.
- `acc` and `prd` deploy to the deployer's home, `/Workspace/Users/${workspace.current_user.userName}/.bundle/<target>/<bundle>` (the CD service principal), with plain names; the convention is dev only. Not under `/Shared`: that is writable by every user, which `validate --strict` rejects, and only the deployer and admins should change acc/prd. A developer running `-t acc` locally gets a separate deployment in their own home, not CD's. Moving `root_path` moves the bundle state too, so when it changes, destroy the old deployment first (from the previous code) or `databricks bundle deployment bind` the existing jobs, or CD creates duplicates. Never put the commit (or anything that changes per deploy) in their `root_path`: bundle state lives under it, so each deploy would be a new deployment with duplicate jobs. They tie a deployment to its release through the commit instead: CD passes `--var git_sha=<sha>`, which becomes the job tag `git_commit` (plus `area`) and the MLflow run / model version tag `git_sha`; `branch_tag` is set to the same sha there only so the variable always has a value. Renaming `bundle.name` moves those folders too: the next deploy starts with fresh state and creates new copies of every job, so destroy the old deployment first (`databricks bundle destroy -t <target>` under the old name).
- **Deleted folder, stale sync snapshot:** the CLI uploads only files changed since its local snapshot (`mlops/.databricks/bundle/dev/sync-snapshots/`). If the deployed folder is deleted in the workspace (UI, another tool), the next deploy succeeds but re-uploads only the recently edited files, and jobs fail with "Unable to access the notebook ...". Delete the snapshot file and redeploy to force a full upload ("Files: N uploaded"). Clean up with `databricks bundle destroy`, not by deleting the folder.
- **Not yet isolated:** the jobs write to fixed runtime names (catalog `mlops_dev`, schema `hotel_booking`, models `hotel_booking_basic` / `hotel_booking_pyfunc`, endpoint `hotel-booking-pyfunc`, experiments `/Shared/hotel-booking-*`). Two branches running the pipeline at once still overwrite each other's data, models and endpoint.

### Notebook imports: introduce in the cell where first used

In `mlops/notebooks` (and llmops notebooks), do NOT hoist all imports to the top of the file. Put each import in the `# COMMAND ----------` cell where it is first used, so the book can show the import alongside the code that needs it. Within each cell's import block, sort per PEP / isort rules (standard library, third party, then first party, alphabetical within groups). See [mlops/notebooks/chapter4_1.model_serving.py](mlops/notebooks/chapter4_1.model_serving.py) as the reference example.

### Notebooks: plain comments only, never `# MAGIC %md`

In every Databricks notebook (`mlops/notebooks`, `llmops/notebooks`), do NOT use `# MAGIC %md` markdown cells. Explain things with plain `#` comments next to the code instead. Keep them short, and keep every line within the ruff `line-length` (90), comments included.

## Testing and dependencies

### `pyspark` must come from `databricks-connect`, never installed on its own

`pyspark` is a transitive dependency of `databricks-feature-engineering` (mlops) and of `databricks-agents` (llmops), and `databricks-connect` is what actually provides a working `pyspark` import. Installing a standalone `pyspark` alongside `databricks-connect` does NOT error, but it silently does not work (the two clash).

- Consequence for tests: use `databricks-connect` for testing. The `ci` extra in [mlops/pyproject.toml](mlops/pyproject.toml) therefore includes `databricks-connect` so that modules importing `pyspark`/`delta` (e.g. `data_loader`, `data_processor`, `common`) import cleanly on a GitHub runner. Unit tests mock the Spark session, so no cluster is started.
- Do not add a bare `pyspark` pin to any extra.

### macOS: LightGBM needs `libomp` (`brew install libomp`)

On a Mac, any test importing `lightgbm` fails at collection with `OSError: dlopen(... lib_lightgbm.dylib): Library not loaded: @rpath/libomp.dylib`. The pip wheel does not bundle OpenMP; install it once with `brew install libomp`. Linux (CI runners) is unaffected. It is a machine setup issue, not a code failure.

### Coverage: `--no-summary` in `addopts` hides the pytest-cov report

`pytest-cov` is in the `dev` and `ci` extras, so coverage runs with `uv run --extra dev pytest tests/ --cov=hotel_booking --cov-report=term-missing`. But the default `addopts` in [mlops/pyproject.toml](mlops/pyproject.toml) (`-s --no-header --no-summary`, kept for clean book output) **suppresses the coverage table** — pytest-cov prints in pytest's terminal-summary hook, which `--no-summary` disables. The run succeeds but you see no numbers. Override it for coverage runs: `uv run --extra dev pytest tests/ -o addopts="-s" --cov=hotel_booking --cov-report=term-missing`. Leave `addopts` itself unchanged.

## MLOps chapters

### Chapter 3: `CatToIntTransformer` is defined inside `LightGBMModel.train`

LightGBM supports integer-encoded categorical features, which often performs better than one-hot encoding (see the LightGBM docs for details). A custom encoder is needed so the model treats the integer-encoded features as categorical, and so earlier-unseen categories get `-1` assigned to avoid errors while computing predictions.

- The `CatToIntTransformer` class is defined *inside* the `train` method of `LightGBMModel` (in [mlops/src/hotel_booking/models/lightgbm_model.py](mlops/src/hotel_booking/models/lightgbm_model.py)). This isn't ideal from a design standpoint, but it avoids needing the `hotel_booking` package available when serving the model, keeping the model self-contained and easier to deploy.
- Better ways to handle private dependencies are covered later, with custom pyfunc models.

### Chapter 3: custom pyfunc wrapper needs `code_paths` + `conda_env` for module-level helpers

`HotelBookingModelWrapper` (in [mlops/src/hotel_booking/models/pyfunc_model_wrapper.py](mlops/src/hotel_booking/models/pyfunc_model_wrapper.py)) is a `mlflow.pyfunc.PythonModel` that loads the sklearn pipeline in `load_context` and post-processes predictions (adds a 5% commission, rounds to 2 decimals) — the functionality of a FastAPI wrapper, but logged with the model.

- The `adjust_price` helper is defined at *module level*, outside the class. It will NOT be importable at the serving step unless the custom package is logged via `code_paths=[...]` and `conda_env=...` in `log_register_model`. Forgetting this gives a serving-time `ModuleNotFoundError`, not a logging error, so it bites late.
- This is the clean alternative to the self-contained `CatToIntTransformer`-inside-`train` trick above: logging the package with `code_paths` + `conda_env` makes all modules accessible regardless of how the code is structured, so helpers can live wherever is natural.
- `log_register_model` takes the wrapped model's `ModelInfo`, the pyfunc model name to register under, the experiment name, tags, and `code_paths`.

### Chapter 4: `client_request_id` never reaches the model; route A/B on `params`

For the A/B testing demo ([mlops/notebooks/chapter4_1a.ab_testing_demo.py](mlops/notebooks/chapter4_1a.ab_testing_demo.py)), the routing key (`booking_id`) must travel in the request body, NOT as `client_request_id`. Two distinct channels carry the same `Booking_ID`, one per consumer:

- `client_request_id` (top-level payload field, used in [mlops/notebooks/chapter6_1.call_endpoint.py](mlops/notebooks/chapter6_1.call_endpoint.py)) is an observability key for the inference-table / monitoring join only. The pyfunc scoring server's `_split_data_and_params` keeps only the `dataframe_records`/`dataframe_split`/`instances`/`inputs` keys plus `params`, and silently discards every other top-level key, including `client_request_id`. So it CANNOT reach `predict` and cannot drive routing.
- `params.booking_id` is the channel that reaches the model. Two hard requirements, each a silent-drop trap: (1) `predict` must declare a `params` argument — the pyfunc wrapper inspects the signature and drops params otherwise; (2) the logged signature must define a params schema (`infer_signature(..., params={"booking_id": "none"})`) — with no params schema, `_enforce_params_schema` drops ALL params to `{}`, and any key not in the schema is filtered out too.
- `params` is per-request, not per-row: one `params` dict applies to the whole request, so a request routes to a single variant. Fine for A/B serving (one booking per call); you cannot split a multi-record batch across variants with one param.
- `PythonModelContext` (the `context` arg) carries artifacts only, not request metadata — it is not a way to read the request id either.
- Verified against mlflow 3.11.1: scoring server `_split_data_and_params` / `invocations`, pyfunc wrapper `predict` param-forwarding, and `models/utils.py::_enforce_params_schema`.

### Chapter 4: `fe.create_training_set` bakes the input df schema into the serving contract

When using `FeatureEngineeringClient.create_training_set(df=train_set, label=..., feature_lookups=[...])` followed by `fe.log_model(training_set=...)`, the served endpoint expects every column of `train_set` at request time (minus the label), even columns the underlying sklearn pipeline never uses.

- Plain `mlflow.sklearn.log_model` + `infer_signature(X_train, ...)` does NOT behave this way; the signature reflects only what was sliced into `X_train`.
- In [mlops/notebooks/chapter4_3.model_serving_feature_lookup.py](mlops/notebooks/chapter4_3.model_serving_feature_lookup.py), this is why `train_set` drops `P_C`, `P_not_C`, `booking_status` (genuinely unused) and `lead_time`, `arrival_month`, `repeated` (re-introduced by lookups/functions) before being passed to `create_training_set`.
- Worth calling out in the book: contrasts cleanly with the non-FE flow shown earlier.

### Chapter 4: serverless resource creation: check-if-exists + pass the usage policy

Creating serverless resources (feature specs, online stores, serving endpoints, ...) raises if the resource already exists, so guard creation (try/except or an existence check) to keep notebooks/jobs idempotent on re-run. See the `create_feature_spec` / `create_online_store` try/except in [mlops/notebooks/chapter4_2.feature_serving.py](mlops/notebooks/chapter4_2.feature_serving.py).

- Online stores must reach the `AVAILABLE` state before you can publish to them, so poll `fe.get_online_store(...)` until ready.
- The budget/usage policy id (`cfg.usage_policy_id`) must be passed to ALL serverless resources, via `budget_policy_id=...` (serving endpoints) or `usage_policy_id=...` (online stores). Omitting it is an easy thing to miss.
- `EndpointCoreConfigInput` requires `name` under databricks-sdk 0.102.0: pass `name=endpoint_name` inside it, e.g. `EndpointCoreConfigInput(name=endpoint_name, served_entities=...)`. Omitting it raises `TypeError: EndpointCoreConfigInput.__init__() missing 1 required positional argument: 'name'`. This bit us in [mlops/src/hotel_booking/models/serving.py](mlops/src/hotel_booking/models/serving.py) and the chapter 4 serving notebooks.

### Chapter 5: override the job cluster with an interactive one in `dev` (classic compute)

When a job uses classic compute, a bundle target can override the job's default (new) job cluster with an existing interactive cluster by setting `cluster_id: <id>` on the target. Jobs then run on that running cluster instead of spinning up a fresh one — commonly done in the `dev` target to speed up iteration and debugging (does not apply to serverless jobs). Pair it with `dynamic_version: true` on the artifact so the latest package is reinstalled whenever the code changes, which matters during active development:

```yaml
targets:
  dev:
    default: true
    mode: development
    cluster_id: 0513-112814-kzixtb9s
    workspace:
      host: <your_host>
      root_path: "/Workspace/Users/${workspace.current_user.userName}/.bundle/${bundle.target}/${bundle.name}"
    artifacts:
      default:
        type: whl
        build: uv build
        path: .
        dynamic_version: true
```

The committed [mlops/databricks.yml](mlops/databricks.yml) keeps the `dev` target on default job clusters (no `cluster_id`, no `dynamic_version`); the override above is the local dev-speed tweak described in the chapter.

## LLMOps chapters

### Vector search: endpoint and index creation are async; wait before using them

Creating a vector search endpoint or index returns before the resource is
`ONLINE`, and `get_index` hands back a usable handle even while the index is
still `PROVISIONING`/updating. Operating on a not-yet-ready resource (e.g.
calling `index.sync()`, `similarity_search()`, or the agent querying it right
after deploy) raises "endpoint/index not ready" errors.

- `VectorSearchManager.create_endpoint_if_not_exists` already waits, via
  `create_endpoint_and_wait`. But `create_or_get_index` uses plain
  `create_delta_sync_index` (no wait), so a freshly created index is returned
  before it is ready. See
  [llmops/src/arxiv_curator/vector_search.py](llmops/src/arxiv_curator/vector_search.py).
- Remedy (databricks-vectorsearch 0.66): use
  `create_delta_sync_index_and_wait`, or call `index.wait_until_ready()` before
  `sync()`/queries; `client.wait_for_endpoint(...)` is the endpoint equivalent.
- Related, separate failure: deleting an endpoint does NOT delete its index.
  `index_exists(endpoint_name=...)` then returns `False` (the endpoint is gone),
  the code calls `create_delta_sync_index`, and UC rejects the still-existing
  index name with "UC entity ... already exists". Drop the orphaned index
  (`client.delete_index(index_name=...)`) before re-creating.

### Trace propagation: agent-framework auth vs an explicit SPN are mutually exclusive

To get production traces flowing to an MLflow experiment, there are two paths, and they must not be mixed. The deciding factor is who authenticates to the experiment, NOT whether you call `agents.deploy` or plain model serving. See [llmops/notebooks/chapter9_2.deploy_agent.py](llmops/notebooks/chapter9_2.deploy_agent.py).

- **Agent-framework auth (default):** call `agents.deploy(...)`. It already authenticates to the MLflow experiment for you (and enables inference tables, creates the UC trace table, and creates the experiment if `MLFLOW_EXPERIMENT_ID` is omitted). It also provisions automatic auth for exactly the resources the agent declared at log/register time via the `resources=[...]` list (the `DatabricksServingEndpoint`, `DatabricksVectorSearchIndex`, `DatabricksGenieSpace`, `DatabricksSQLWarehouse`, `DatabricksTable`, ... in [llmops/notebooks/chapter8_4.evaluate_log_register_agent.py](llmops/notebooks/chapter8_4.evaluate_log_register_agent.py)). This is the auth that breaks: if you set `DATABRICKS_CLIENT_ID` / `DATABRICKS_CLIENT_SECRET` / `DATABRICKS_HOST` in `environment_vars`, they override that framework-managed resource auth, and the agent can no longer reach the resources from its `resources=[...]` list (vector search, Lakebase, Genie, etc.). So in this mode you MUST NOT set those three. Pass only the app-level vars (`GIT_SHA`, `MODEL_VERSION`, `MODEL_SERVING_ENDPOINT_NAME`, `MLFLOW_EXPERIMENT_ID`, and the `LAKEBASE_SP_*` your code reads).
- **Explicit-SPN auth:** create a service principal, grant it `CAN_EDIT` on the experiment, and supply it via `DATABRICKS_CLIENT_ID` / `DATABRICKS_CLIENT_SECRET` / `DATABRICKS_HOST` plus `ENABLE_MLFLOW_TRACING=true` and `MLFLOW_EXPERIMENT_ID`. Once you take on the SPN yourself, the deployment command (`agents.deploy` or `model_serving`) no longer matters, both work. This is the only way to propagate traces when NOT using the agent framework.

So: either let the framework own auth and never set `DATABRICKS_CLIENT_ID`, or own the SPN yourself and set it everywhere. Half-and-half breaks resource auth.

Two more sharp edges with `agents.deploy`:

- **UC-backed experiments do not work for traces yet.** `agents.deploy` provisions a UC trace table, but if the MLflow experiment is created with UC as its backend, trace propagation does not work at the time of writing. Use a classic (non-UC) experiment so traces land where the auth above makes them work.
- **Secrets are resolved at deploy time, not pulled live.** Secret references in `environment_vars` (e.g. `f"{{secrets/{secret_scope}/client-secret}}"`) are evaluated once, at the moment of deployment. The running agent does not re-read the scope. So if you rotate a secret and invalidate the old value, the live agent keeps using the stale value and breaks. To rotate safely: write the new secret, REDEPLOY the agent (so it picks up the new value) while the old value is still valid, and only then invalidate the old one.
