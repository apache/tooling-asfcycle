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
import pathlib
import subprocess
import zipfile
from typing import Any

import pytest

import asfcycle.config as config
import asfcycle.phase as phase
import asfcycle.settings as settings
import asfcycle.version as version
import asfcycle.wheel as wheel


@pytest.fixture
def repository(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@example.org")
    for name in ("PRE_COMMIT_FROM_REF", "PRE_COMMIT_REMOTE_BRANCH", "PRE_COMMIT_TO_REF"):
        monkeypatch.delenv(name, raising=False)
    subprocess.run(["git", "init", "--quiet", "--bare", "-b", "main", str(tmp_path / "origin.git")], check=True)
    subprocess.run(["git", "init", "--quiet", "-b", "main", str(tmp_path / "work")], check=True)
    monkeypatch.chdir(tmp_path / "work")
    _git("remote", "add", "origin", str(tmp_path / "origin.git"))


@pytest.mark.parametrize(
    ("history", "error"),
    [
        ([("0.0.1.dev0+dev", "0.0"), ("0.0.1", "0.0"), ("0.0.2.dev0+dev", "0.0")], None),
        ([("0.0.1.dev0+dev", "0.0"), ("0.0.3", "0.0")], "must be 0.0.1.dev0+dev or 0.0.1 after 0.0.1.dev0+dev"),
        ([("0.0.0.dev0+dev", "0.0")], "version 0.0.0.dev0+dev must be 0.0.N or 0.0.N.dev0+dev"),
        ([("0.2.0.dev0+dev", "0.2"), ("0.2.0", "0.2"), ("0.3.0.dev0+dev", "0.3")], None),
        ([("0.2.0.dev0+dev", "0.2"), ("0.3.1.dev0+dev", "0.3")], "must be 0.3.0.dev0+dev after 0.2.0.dev0+dev"),
        ([(None, "0.0"), ("0.0.1.dev0+dev", "0.0")], None),
        ([(None, "0.0"), ("0.0.2.dev0+dev", "0.0")], "must be 0.0.1.dev0+dev after None"),
    ],
)
def test_version_history(
    repository: None, monkeypatch: pytest.MonkeyPatch, history: list[tuple[str | None, str]], error: str | None
) -> None:
    for number, series in history:
        if number is None:
            _git("commit", "--quiet", "--allow-empty", "-m", "Empty")
            continue
        _commit(number, series=series)
        if "dev" not in number:
            _git("tag", f"v{number}")
    monkeypatch.setenv("PRE_COMMIT_TO_REF", "HEAD")
    errors = version.check()
    assert (errors == []) if (error is None) else (error in errors[0])


@pytest.mark.parametrize("merges", [True, False])
def test_version_merges(repository: None, monkeypatch: pytest.MonkeyPatch, merges: bool) -> None:
    _commit("0.2.0.dev0+dev", series="0.2", merges=merges)
    _git("checkout", "--quiet", "-b", "side")
    pathlib.Path("side.txt").write_text("side\n")
    _git("add", "side.txt")
    _git("commit", "--quiet", "-m", "Side")
    _git("checkout", "--quiet", "main")
    _git("merge", "--quiet", "--no-ff", "-m", "Merge", "side")
    monkeypatch.setenv("PRE_COMMIT_TO_REF", "HEAD")
    errors = version.check()
    assert (errors == []) if merges else ("merge commits are not allowed" in errors[0])


def test_version_staged(repository: None) -> None:
    _commit("0.0.1.dev0+dev")
    pathlib.Path("pyproject.toml").write_text(_pyproject("0.0.2.dev0+dev"))
    _git("add", "pyproject.toml")
    assert version.check() == [
        "staged changes: version must be 0.0.1.dev0+dev or 0.0.1 after 0.0.1.dev0+dev, not 0.0.2.dev0+dev",
        "staged changes: uv.lock records version 0.0.1.dev0+dev, not 0.0.2.dev0+dev",
    ]


def test_phase(repository: None, monkeypatch: pytest.MonkeyPatch) -> None:
    _commit("0.0.1.dev0+dev")
    _git("push", "--quiet", "origin", "main")
    phase.release()
    assert config.read(None).version == "0.0.1"
    assert "refs/tags/v0.0.1" in _git("ls-remote", "origin")
    phase.develop()
    assert config.read(None).version == "0.0.2.dev0+dev"
    assert _git("log", "--format=%s", "origin/main").splitlines()[:2] == ["Start 0.0.2 development", "Release 0.0.1"]
    monkeypatch.setenv("PRE_COMMIT_TO_REF", "HEAD")
    assert version.check() == []
    monkeypatch.setenv("PRE_COMMIT_REMOTE_BRANCH", "refs/tags/v0.0.1")
    monkeypatch.setenv("PRE_COMMIT_TO_REF", "v0.0.1")
    assert version.check() == []


def test_phase_refuses_changes(repository: None) -> None:
    _commit("0.0.1.dev0+dev")
    _git("push", "--quiet", "origin", "main")
    pathlib.Path("uv.lock").write_text("")
    with pytest.raises(SystemExit, match="commit or restore your changes"):
        phase.release()


def test_settings(repository: None, monkeypatch: pytest.MonkeyPatch) -> None:
    _commit("0.0.1.dev0+dev")
    environment = {
        "can_admins_bypass": False,
        "deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True},
    }
    rules = {"custom_deployment_protection_rules": [{"app": {"id": 5744143}, "enabled": True}]}
    responses: dict[str, Any] = {
        "/repos/apache/demo/rulesets?per_page=100": [
            {"name": "Main branch", "id": 1},
            {"name": "Release tags", "id": 2},
        ],
        "/repos/apache/demo/rulesets/1": _ruleset(
            "branch", "refs/heads/main", "deletion", "non_fast_forward", "required_linear_history"
        ),
        "/repos/apache/demo/rulesets/2": _ruleset("tag", "refs/tags/v*", "deletion", "update"),
        "/repos/apache/demo/environments/pypi": environment,
        "/repos/apache/demo/environments/pypi/deployment-branch-policies": {
            "branch_policies": [{"name": "v*", "type": "tag"}]
        },
        "/repos/apache/demo/environments/pypi/deployment_protection_rules": rules,
    }
    monkeypatch.setenv("GITHUB_REPOSITORY", "apache/demo")
    monkeypatch.setattr(settings, "_get", responses.__getitem__)
    assert settings.check() == []
    environment["can_admins_bypass"] = True
    rules["custom_deployment_protection_rules"][0]["enabled"] = False
    assert settings.check() == [
        "the pypi environment lets administrators bypass its protection rules",
        "the pypi environment does not have the apache-trusted-releases-gate App enabled",
    ]


def test_wheel(repository: None, tmp_path: pathlib.Path) -> None:
    pathlib.Path("src/demo").mkdir(parents=True)
    pathlib.Path("src/demo/__init__.py").write_text("")
    _commit("0.0.1", project='license-files = ["LICENSE"]\nscripts = { demo = "demo:main" }\n')
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "demo-0.0.1.tar.gz").write_bytes(b"")
    names = ["demo/__init__.py", *(f"demo-0.0.1.dist-info/{name}" for name in ("METADATA", "RECORD", "WHEEL"))]
    _wheel(dist / "demo-0.0.1-py3-none-any.whl", [*names, "demo-0.0.1.dist-info/entry_points.txt"])
    assert wheel.check(str(dist)) == ["missing demo-0.0.1.dist-info/licenses/LICENSE"]
    _wheel(dist / "demo-0.0.1-py3-none-any.whl", [*names, "demo-0.0.1.dist-info/licenses/LICENSE", "demo/extra.py"])
    assert wheel.check(str(dist)) == ["missing demo-0.0.1.dist-info/entry_points.txt", "unexpected demo/extra.py"]
    _wheel(dist / "demo-0.0.2-py3-none-any.whl", names)
    assert "must contain exactly" in wheel.check(str(dist))[0]


def _commit(number: str, series: str = "0.0", merges: bool = False, project: str = "") -> None:
    tool = (
        ""
        if ((series == "0.0") and (not merges))
        else f'[tool.asfcycle]\nseries = "{series}"\nmerges = {str(merges).lower()}\n'
    )
    pathlib.Path("pyproject.toml").write_text(_pyproject(number, project) + tool)
    pathlib.Path("uv.lock").write_text(
        f'version = 1\n\n[[package]]\nname = "demo"\nversion = "{number}"\nsource = {{ editable = "." }}\n'
    )
    _git("add", "--all")
    _git("commit", "--quiet", "-m", number)


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, check=True, text=True).stdout


def _pyproject(number: str, project: str = "") -> str:
    return f'[project]\nname = "demo"\nversion = "{number}"\n{project}\n'


def _ruleset(target: str, ref: str, *rules: str) -> dict[str, Any]:
    conditions = {"ref_name": {"include": [ref], "exclude": []}}
    return {
        "target": target,
        "enforcement": "active",
        "conditions": conditions,
        "rules": [{"type": rule} for rule in rules],
    }


def _wheel(path: pathlib.Path, names: list[str]) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        for name in names:
            archive.writestr(name, "")
