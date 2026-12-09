# Licensed to the Apache Software Foundation (ASF) under one
# or more contributor license agreements.  See the NOTICE file
# distributed with this work for additional information
# regarding copyright ownership.  The ASF licenses this file
# to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.

import os
import re
from typing import Final

import asfcycle.config as config
import asfcycle.git as git

_ZERO: Final = "0" * 40


def check() -> list[str]:
    remote_ref = os.environ.get("PRE_COMMIT_REMOTE_BRANCH", "")
    start = os.environ.get("PRE_COMMIT_FROM_REF", _ZERO)
    end = os.environ.get("PRE_COMMIT_TO_REF", "")
    if remote_ref.startswith("refs/tags/v") and end:
        return [*_check_commit(end), *_check_tag(remote_ref.removeprefix("refs/tags/"), end)]
    if remote_ref.startswith("refs/pull/") and end:
        return _check_pull(start, end)
    if end:
        return _check_range(start, end)
    return _check("staged changes", "HEAD" if git.exists("HEAD") else None, "")


def parse(series: str, version: str) -> tuple[int, bool] | None:
    match = re.fullmatch(rf"{re.escape(series)}\.(0|[1-9][0-9]*)(\.dev0\+dev)?", version)
    if (match is None) or (int(match[1]) < _first(series)):
        return None
    return int(match[1]), (match[2] is not None)


def _allowed(previous: str | None, series: str) -> tuple[str, ...]:
    parsed = parse(series, previous or "")
    if parsed is None:
        return (f"{series}.{_first(series)}.dev0+dev",)
    number, dev = parsed
    if dev:
        return (f"{series}.{number}.dev0+dev", f"{series}.{number}")
    return (f"{series}.{number + 1}.dev0+dev",)


def _check(label: str, parent: str | None, revision: str) -> list[str]:
    if not git.exists(f"{revision}:pyproject.toml"):
        return []
    project = config.read(revision)
    previous = None if (parent is None) else config.version(parent)
    errors = []
    if parse(project.series, project.version) is None:
        errors.append(f"{label}: version {project.version} must be {project.series}.N or {project.series}.N.dev0+dev")
    elif project.version not in (allowed := _allowed(previous, project.series)):
        errors.append(f"{label}: version must be {' or '.join(allowed)} after {previous}, not {project.version}")
    if (locked := config.locked(revision, project.name)) != project.version:
        errors.append(f"{label}: uv.lock records version {locked}, not {project.version}")
    return errors


def _check_commit(commit: str) -> list[str]:
    if git.exists(f"{commit}^2") and (not config.read(commit).merges):
        return [f"{commit[:12]}: merge commits are not allowed, so rebase instead"]
    parent = f"{commit}^" if git.exists(f"{commit}^") else None
    return _check(commit[:12], parent, commit)


def _check_pull(start: str, end: str) -> list[str]:
    merge = _check("pull request merge", f"{end}^1", end)
    if config.read(end).merges:
        return merge
    return [*_check_range(start, f"{end}^2"), *merge]


def _check_range(start: str, end: str) -> list[str]:
    span = end if (start == _ZERO) else f"{start}..{end}"
    errors = []
    for commit in git.output("rev-list", "--reverse", "--first-parent", span).split():
        errors.extend(_check_commit(commit))
        for tag in git.output("tag", "--points-at", commit, "--list", "v*").split():
            errors.extend(_check_tag(tag, commit))
    return errors


def _check_tag(tag: str, commit: str) -> list[str]:
    project = config.read(commit)
    version = project.version
    parsed = parse(project.series, version)
    errors = []
    if (parsed is None) or parsed[1]:
        errors.append(f"tag {tag}: commit {commit[:12]} has version {version}, which is not a release")
    elif tag != f"v{version}":
        errors.append(f"tag {tag}: commit {commit[:12]} has version {version}, so the tag must be v{version}")
    main = "refs/heads/main" if git.exists("refs/heads/main") else "refs/remotes/origin/main"
    if git.resolve(f"{commit}^{{commit}}") not in git.output("rev-list", "--first-parent", main).split():
        errors.append(f"tag {tag}: commit {commit[:12]} is not on main")
    return errors


def _first(series: str) -> int:
    return 1 if (series == "0.0") else 0
