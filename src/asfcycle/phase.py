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

import pathlib
import re
import sys
from typing import NoReturn

import asfcycle.config as config
import asfcycle.git as git
import asfcycle.version as version


def develop() -> None:
    _check_main()
    project = config.read(None)
    number = _number(project, False, "develop")
    if git.resolve(f"refs/tags/v{project.version}^{{commit}}") != git.resolve("HEAD"):
        _fail(f"the latest commit on main is not tagged v{project.version}")
    upcoming = f"{project.series}.{number + 1}"
    _set_version(project, f"{upcoming}.dev0+dev")
    _commit(f"Start {upcoming} development")
    if not git.succeeds("push", "origin", "main"):
        _fail("the push failed, so the commit is only local", "fix the problem, then run git push origin main")


def release() -> None:
    _check_main()
    project = config.read(None)
    released = f"{project.series}.{_number(project, True, 'release')}"
    tag = f"v{released}"
    if git.exists(f"refs/tags/{tag}"):
        _fail(f"{tag} already exists")
    _set_version(project, released)
    _commit(f"Release {released}")
    if not git.succeeds("tag", tag):
        _fail(
            "the tag failed, so the release commit is only local",
            f"fix the problem, then run git tag {tag} and git push --atomic origin main {tag}",
        )
    if not git.succeeds("push", "--atomic", "origin", "main", tag):
        _fail(
            "the push failed, so the release commit and tag are only local",
            f"fix the problem, then run git push --atomic origin main {tag}",
        )


def _check_main() -> None:
    if git.output("branch", "--show-current").strip() != "main":
        _fail("switch to main first")
    if git.output("status", "--porcelain", "--untracked-files=no"):
        _fail("commit or restore your changes to tracked files first")
    if not git.succeeds("fetch", "--quiet", "--tags", "origin"):
        _fail("could not fetch from origin")
    if git.resolve("HEAD") == git.resolve("origin/main"):
        return
    if git.succeeds("merge-base", "--is-ancestor", "HEAD", "origin/main"):
        _fail("main is behind origin/main, so run git pull --ff-only first")
    _fail("main has commits that are not on origin/main, so push them and let CI pass first")


def _commit(message: str) -> None:
    if not git.succeeds("commit", "-am", message):
        _fail("the commit failed", "undo the version change with git restore pyproject.toml uv.lock")


def _fail(*lines: str) -> NoReturn:
    sys.exit("\n".join(f"asfcycle: {line}" for line in lines))


def _number(project: config.Project, dev: bool, command: str) -> int:
    parsed = version.parse(project.series, project.version)
    if (parsed is None) or (parsed[1] != dev):
        suffix = ".dev0+dev" if dev else ""
        _fail(f"the version is {project.version}, but {command} needs {project.series}.N{suffix}")
    return parsed[0]


def _set_version(project: config.Project, new: str) -> None:
    old = re.escape(project.version)
    name = re.escape(config.normalise(project.name, "-"))
    pyproject = _substitute("pyproject.toml", rf'^(version\s*=\s*"){old}(")', new)
    lock = _substitute("uv.lock", rf'^(name = "{name}"\nversion = "){old}("\nsource = \{{ editable = "\." \}})$', new)
    pathlib.Path("pyproject.toml").write_text(pyproject)
    pathlib.Path("uv.lock").write_text(lock)
    unexpected = git.output("diff", "--numstat") != "1\t1\tpyproject.toml\n1\t1\tuv.lock\n"
    if unexpected or (config.read(None).version != new) or (config.locked(None, project.name) != new):
        _fail(
            "the version change was not exactly the two version lines",
            "check git diff, then git restore pyproject.toml uv.lock",
        )


def _substitute(path: str, pattern: str, new: str) -> str:
    text, count = re.subn(
        pattern, lambda match: f"{match[1]}{new}{match[2]}", pathlib.Path(path).read_text(), flags=re.MULTILINE
    )
    if count != 1:
        _fail(f"could not find the version line in {path}")
    return text
