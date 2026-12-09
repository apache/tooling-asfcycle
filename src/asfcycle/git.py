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

import subprocess


def exists(revision: str) -> bool:
    return resolve(revision) is not None


def output(*args: str) -> str:
    return subprocess.run(["git", *args], stdout=subprocess.PIPE, check=True, text=True).stdout


def resolve(revision: str) -> str | None:
    result = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", revision], capture_output=True, check=False, text=True
    )
    return result.stdout.strip() if (result.returncode == 0) else None


def succeeds(*args: str) -> bool:
    return subprocess.run(["git", *args], check=False).returncode == 0
