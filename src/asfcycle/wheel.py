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
import zipfile

import asfcycle.config as config
import asfcycle.git as git


def check(directory: str) -> list[str]:
    project = config.read(None)
    stem = f"{config.normalise(project.name, '_')}-{project.version}"
    expected = sorted([f"{stem}-py3-none-any.whl", f"{stem}.tar.gz"])
    found = sorted(path.name for path in pathlib.Path(directory).iterdir() if not path.name.startswith("."))
    if found != expected:
        return [f"{directory} must contain exactly {expected}, not {found}"]
    with zipfile.ZipFile(pathlib.Path(directory) / f"{stem}-py3-none-any.whl") as wheel:
        names = [name for name in wheel.namelist() if not name.endswith("/")]
    if len(names) != len(set(names)):
        return ["the wheel contains duplicate entries"]
    wanted = _wanted(project, f"{stem}.dist-info")
    errors = [f"missing {name}" for name in sorted(wanted - set(names))]
    errors.extend(f"unexpected {name}" for name in sorted(set(names) - wanted))
    return errors


def _wanted(project: config.Project, dist_info: str) -> set[str]:
    metadata = project.pyproject["project"]
    backend = project.pyproject.get("tool", {}).get("uv", {}).get("build-backend", {})
    module = backend.get("module-name", config.normalise(project.name, "_"))
    package = {path.removeprefix("src/") for path in git.output("ls-files", "-z", f"src/{module}").split("\0") if path}
    files = ["METADATA", "RECORD", "WHEEL", *(f"licenses/{name}" for name in metadata.get("license-files", []))]
    if {"entry-points", "gui-scripts", "scripts"} & metadata.keys():
        files.append("entry_points.txt")
    return package | {f"{dist_info}/{name}" for name in files}
