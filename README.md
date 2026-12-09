# asfcycle

asfcycle releases ASF Python packages to PyPI through [Apache Trusted Releases](https://releases.apache.org/) (ATR). It replaces the release scripts that each repository used to copy: `phase.sh`, `check_version.py`, `check_github_settings.py`, `check_uv_pins.py` and `check_wheel.py`.

## Releasing

Between releases, the version on `main` is that of the next release with `.dev0+dev` appended, such as `0.0.3.dev0+dev`. The `+dev` makes it a local version, which PyPI will not accept, so a build from source can never be published as a release. The `.dev0` makes it a pre-release, so installers that can see both choose the release.

To release, run this on an up to date `main`:

```shell
uv run --frozen --only-group release asfcycle release
```

It changes the version to `0.0.3`, commits, tags that commit `v0.0.3`, and pushes the commit and the tag together. The tag starts the publish workflow, which checks the repository's settings and version history, builds the package, checks the wheel, and runs the tests. It then waits until two people approve the release at https://releases.apache.org/gates, confirms the approval with ATR, and uploads to PyPI.

Straight afterwards, run this to change the version to `0.0.4.dev0+dev`, commit, and push:

```shell
uv run --frozen --only-group release asfcycle develop
```

If the push fails, `release` says how to retry it. If the checks fail on the tag or the release is not approved, its number is spent, because a `v` tag can be neither deleted nor moved. Run `develop` as usual, fix what was wrong, and release the next number. If something was merged after `release` and before `develop`, `develop` refuses, so change the version in `pyproject.toml` and `uv.lock` by hand, commit, and push.

## Checks

- `asfcycle check version` checks the version scheme. On its own it checks the staged changes, and prek and CI give it the commits to check in `PRE_COMMIT_FROM_REF`, `PRE_COMMIT_TO_REF` and `PRE_COMMIT_REMOTE_BRANCH`. A commit without `pyproject.toml`, such as an empty first commit, is skipped, and the next commit must have the first development version.
- `asfcycle check settings` checks the `Main branch` and `Release tags` rulesets and the `pypi` environment through the GitHub API, including that administrators cannot bypass the environment and that the ATR gate App protects it. It reads the repository from `GITHUB_REPOSITORY`. GitHub shows the actors who can bypass a ruleset only to administrators, so it checks those only when run with an administrator's `GITHUB_TOKEN`.
- `asfcycle check pins` checks that every workflow uses the same `setup-uv` commit with `version: "latest-known"`, and that this uv is within the `uv_build` range in `pyproject.toml`.
- `asfcycle check wheel dist` checks that `dist` holds only the sdist and wheel of the current version, and that the wheel holds exactly the tracked files under `src/<module>` and the expected metadata.

## Using asfcycle in a repository

Pin an exact version in a `release` dependency group, and run `uv lock`:

```toml
[dependency-groups]
release = ["asfcycle==0.0.1"]
```

asfcycle needs Python 3.11 or later, so a project that still supports Python 3.10 must also add:

```toml
[tool.uv.dependency-groups]
release = { requires-python = ">=3.11" }
```

To upgrade, change the pin and run `uv lock` again, so that each upgrade is a reviewed change.

Always run asfcycle as `uv run --frozen --only-group release asfcycle`. `--frozen` runs the version in `uv.lock` without resolving again, so a developer's own uv settings cannot change it, and `--only-group release` runs it without building the project.

Add the asfcycle steps from this repository's workflows and `prek.toml` to the repository's own, and keep its own build and test steps. In the publish workflow, all four checks run in a `check` job that downloads the built files, so asfcycle never runs in the jobs that build, test and upload them.

A repository whose releases are `0.0.N`, starting at `0.0.1`, and whose `main` has no merge commits, needs no configuration. Otherwise, add a table to `pyproject.toml`:

```toml
[tool.asfcycle]
series = "0.2"
merges = true
```

`series` is the first two parts of the version. Releases in a series start at `.0`, except in the `0.0` series, where they start at `0.0.1`. To start a new series, change `series` and set the version to the first development version of the new series, such as `0.3.0.dev0+dev`, in one commit.

`merges = true` allows merge commits on `main`. asfcycle then follows only the first parent of each merge, checks a pull request by its merge result alone, and does not require the linear history rule on `main`.

Each commit is checked against the configuration in its own `pyproject.toml`.

## Releasing asfcycle itself

The `release` group of asfcycle names asfcycle without a version, which uv installs from the checkout. So in this repository the same commands and workflows run the code being released, and the first release needs no earlier one.

Before that first release, Infra must install the ATR gate App on the repository, enable it on the `pypi` environment, and turn off administrator bypass there. Two members of ASF Tooling must approve an ATR gate for `.github/workflows/publish.yml` and `v*` tags, and PyPI must have a pending trusted publisher for `asfcycle` that names this repository, `publish.yml` and the `pypi` environment. The settings workflow should then pass.

Run `uv run prek install` once after cloning.

## Reporting issues

Report bugs at https://github.com/apache/tooling-asfcycle/issues.

**Do NOT report security vulnerabilities through public GitHub issues.** Please report security vulnerabilities to the Apache Security Team by emailing **security@apache.org**. This is a private mailing list. Please send one plain-text, unencrypted, email for each vulnerability you are reporting. For complete details on reporting and the process, see the [ASF Security Team](https://www.apache.org/security/) page.

## Keeping your branch up to date

`main` has no merge commits, which are the commits that `git merge` and a plain `git pull` make when they join two lines of work. GitHub refuses any push to `main` that contains one, and the checks fail on any pull request that contains one.

So never merge `main` into your branch. To catch up, move your commits on top of the latest `main`, then replace your branch on GitHub:

```shell
git pull --rebase origin main
git push --force-with-lease
```

The button on a pull request page that updates the branch merges by default, so if you use it, choose its rebase option instead. If you push to `main` directly, run `git config pull.rebase true` once, so that `git pull` never makes a merge commit.
