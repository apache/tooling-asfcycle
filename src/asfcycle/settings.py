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

import http.client
import json
import os
import sys
from typing import Any, Final

import asfcycle.config as config

_ENVIRONMENT: Final = "pypi"
_GATE_APP: Final = 5744143


def check() -> list[str]:
    repository = os.environ["GITHUB_REPOSITORY"]
    return [*_rulesets_errors(repository, config.read(None).merges), *_environment_errors(repository)]


def _environment_errors(repository: str) -> list[str]:
    path = f"/repos/{repository}/environments/{_ENVIRONMENT}"
    environment = _get(path)
    errors = []
    if environment["can_admins_bypass"]:
        errors.append(f"the {_ENVIRONMENT} environment lets administrators bypass its protection rules")
    if environment["deployment_branch_policy"] != {"protected_branches": False, "custom_branch_policies": True}:
        errors.append(f"the {_ENVIRONMENT} environment is not restricted to custom policies")
    elif _policies(path) != [("v*", "tag")]:
        errors.append(f"the {_ENVIRONMENT} environment is not restricted to v* tags")
    rules = _get(f"{path}/deployment_protection_rules")["custom_deployment_protection_rules"]
    if not any((rule["app"]["id"] == _GATE_APP) and rule["enabled"] for rule in rules):
        errors.append(f"the {_ENVIRONMENT} environment does not have the apache-trusted-releases-gate App enabled")
    return errors


def _get(path: str) -> Any:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "asfcycle"}
    if token := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    connection = http.client.HTTPSConnection("api.github.com", timeout=30)
    connection.request("GET", path, headers=headers)
    response = connection.getresponse()
    if response.status != 200:
        sys.exit(f"ERROR: GET {path} returned HTTP {response.status}")
    return json.load(response)


def _policies(path: str) -> list[tuple[str, str]]:
    return [
        (policy["name"], policy["type"]) for policy in _get(f"{path}/deployment-branch-policies")["branch_policies"]
    ]


def _ruleset_errors(name: str, ruleset: Any, expected: tuple[str, str, frozenset[str]]) -> list[str]:
    target, ref, rules = expected
    errors = []
    if (ruleset["target"], ruleset["enforcement"]) != (target, "active"):
        errors.append(f"the {name} ruleset is not an active {target} ruleset")
    if ruleset["conditions"]["ref_name"] != {"include": [ref], "exclude": []}:
        errors.append(f"the {name} ruleset does not cover exactly {ref}")
    if not (rules <= {rule["type"] for rule in ruleset["rules"]}):
        errors.append(f"the {name} ruleset does not have the rules {sorted(rules)}")
    if ruleset.get("bypass_actors"):
        errors.append(f"the {name} ruleset has bypass actors")
    return errors


def _rulesets(merges: bool) -> dict[str, tuple[str, str, frozenset[str]]]:
    main = {"deletion", "non_fast_forward"} if merges else {"deletion", "non_fast_forward", "required_linear_history"}
    return {
        "Main branch": ("branch", "refs/heads/main", frozenset(main)),
        "Release tags": ("tag", "refs/tags/v*", frozenset({"deletion", "update"})),
    }


def _rulesets_errors(repository: str, merges: bool) -> list[str]:
    ids = {ruleset["name"]: ruleset["id"] for ruleset in _get(f"/repos/{repository}/rulesets?per_page=100")}
    errors = []
    for name, expected in _rulesets(merges).items():
        if name not in ids:
            errors.append(f"the {name} ruleset is missing")
            continue
        errors.extend(_ruleset_errors(name, _get(f"/repos/{repository}/rulesets/{ids[name]}"), expected))
    return errors
