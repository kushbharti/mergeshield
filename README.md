# MergeShield Runtime

Your agent changed the code. MergeShield checks whether your login wall still stands.

Hackathon track: Keep Your Agent in Check.

## Problem and approach

A PR can remove a login requirement while ordinary tests stay green. MergeShield runs the base
and PR versions of a FastAPI app in separate processes, sends the same anonymous requests, and
fails when a `401`/`403` becomes something else. Protection moved to a router, the app or
middleware still passes, because behavior is compared, not source code.

## How it works

1. Read settings from the base revision.
2. List base routes from FastAPI's route registry, including hidden and router routes.
3. Probe base, then the PR, with the same method, path and body.
4. Report. Exit 0 = pass or not applicable, 1 = regression, 2 = setup error.

A regression means rejection behavior changed. It does not prove data was exposed.

## Install

1. Copy `.chainguard/ci.yaml` and the `mergeshield/` folder into your repository.
   If you already have a `ci.yaml`, save ours as `.chainguard/mergeshield.yaml`.
2. Set `mergeshield/settings.json`. Use `{}` if your app is `app.main:app` and
   `requirements.txt` is in the repository root.
3. Merge these files into `main` before opening pull requests.
4. Make **Chainguard Checks (presubmit)** a required check.

Tested on a second project, AKJilani/FastAPI_SQLite, with `{}` as settings and
no changes to the scanner's code.

## Configure (`mergeshield/settings.json`)

| Key            | Default            | Meaning                                                |
| -------------- | ------------------ | ------------------------------------------------------ |
| `app_dir`      | `.`                | Folder to import from                                  |
| `app`          | `app.main:app`     | `module:variable`                                      |
| `requirements` | `requirements.txt` | Relative to `app_dir`                                  |
| `env`          | `{}`               | Fake values only, such as a throwaway `DATABASE_URL`   |
| `exclude`      | `[]`               | For example `"POST /payments"`; reported as not tested |
| `path_params`  | `{}`               | `{"order_id": 1}`; unlisted parameters use `1`         |
| `bodies`       | `{}`               | `{"POST /notes": {"text": "x"}}`                       |
| `timeout`      | `60`               | Seconds per revision                                   |

A disposable database must be one the app can create itself (for example SQLite in a lifespan
handler). MergeShield does not start database servers.

## Local setup (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install "fastapi==0.169.0" "httpx==0.28.1" pytest ruff mypy
python -m pytest
ruff check .
mypy mergeshield
```

## Reproduce fail, fix, pass

```powershell
git init; git add -A; git commit -m "protected baseline"
python mergeshield/scan.py --base HEAD    # PASS
# In demo-app/app/main.py change @app.get("/profile", dependencies=[Depends(user)])
# to @app.get("/profile")
python mergeshield/scan.py --base HEAD    # FAILED: 401 to 200
git restore demo-app/app/main.py
python mergeshield/scan.py --base HEAD    # PASS
```

The demo covers endpoint, router and middleware protection, POST, DELETE and path parameters.
Application-wide protection is covered in the tests. All data is fictional.

## Chainguard and pull requests

```powershell
chainctl checks validate .
```

Push the baseline to `main`, open a branch with the regression, confirm the Check is red,
restore the line, push, and confirm it is green. That PR is your best save.
The Check reaches `pypi.org` and `files.pythonhosted.org` to install dependencies.
It uses `CHAINGUARD_BASE_REVISION` for the base.

## Security

The Check runs code from the PR and installs its dependencies. The only isolation is the
Check's VM; a subprocess is not a sandbox. Give it no secrets and no route to real services.
State-changing requests are sent, so never point `env` at anything real.
The scanner is run from the base revision, so editing it in a PR has no effect on that run.

## Limitations

- Only routes that returned `401`/`403` on base are checked. New unprotected routes are not.
- Malicious PR code can forge results: the app and the worker share a process.
- The PyPI network access also applies while the app is running.
- A PR can change dependencies or the Check definition. Review both.
- Auth inside a handler that needs a valid body requires a `bodies` entry.
- Lost roles or scopes, mounted sub-apps and WebSockets are not tested.
- A rate limiter or a crash can cause a false alarm or hide the real check.
- A passing result says nothing about the security of the whole application.

## Troubleshooting

`SETUP ERROR` prints the failing step. Check `app_dir`, `app`, missing variables in `env`,
and the dependency file.

## Submission checklist

- [x] MIT license, README, local tests
- [ ] `chainctl checks validate` and a real Check run
- [ ] Public GitHub repository
- [ ] Second independent repository
- [ ] Best-save PR from the hackathon
- [ ] Demo video under 3 minutes
- [ ] Feedback on Chainguard Checks
- [ ] "Built during Checkmate" note

## License and acknowledgement

MIT. The first version was written with Claude.
