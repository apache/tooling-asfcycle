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

import dataclasses
import pathlib
import re
import sys
import tomllib
from typing import Any, Final

import asfcycle.git as git

_KEYS: Final = frozenset({"merges", "series"})
_SERIES: Final = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


@dataclasses.dataclass(frozen=True)
class Project:
    name: str
    version: str
    series: str
    merges: bool
    pyproject: dict[str, Any]


def locked(revision: str | None, name: str) -> str | None:
    packages = tomllib.loads(_read(revision, "uv.lock")).get("package", [])
    for package in packages:
        if (package["name"] == normalise(name, "-")) and (package.get("source") == {"editable": "."}):
            return package.get("version")
    return None


def normalise(name: str, separator: str) -> str:
    return re.sub(r"[-_.]+", separator, name).lower()


def read(revision: str | None) -> Project:
    pyproject = tomllib.loads(_read(revision, "pyproject.toml"))
    settings = pyproject.get("tool", {}).get("asfcycle", {})
    series = settings.get("series", "0.0")
    merges = settings.get("merges", False)
    if unknown := sorted(settings.keys() - _KEYS):
        sys.exit(f"ERROR: pyproject.toml: [tool.asfcycle] has unknown keys {unknown}")
    if not (isinstance(series, str) and _SERIES.fullmatch(series)):
        sys.exit(f"ERROR: pyproject.toml: [tool.asfcycle] series must be a string such as 0.2, not {series!r}")
    if not isinstance(merges, bool):
        sys.exit(f"ERROR: pyproject.toml: [tool.asfcycle] merges must be true or false, not {merges!r}")
    project = pyproject["project"]
    return Project(project["name"], project["version"], series, merges, pyproject)


def version(revision: str) -> str | None:
    if not git.exists(f"{revision}:pyproject.toml"):
        return None
    return tomllib.loads(_read(revision, "pyproject.toml"))["project"]["version"]


def _read(revision: str | None, path: str) -> str:
    if revision is None:
        return pathlib.Path(path).read_text()
    return git.output("show", f"{revision}:{path}")
