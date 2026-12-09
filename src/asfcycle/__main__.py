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

import argparse
import os
import sys
from typing import Final

import asfcycle.git as git
import asfcycle.phase as phase
import asfcycle.pins as pins
import asfcycle.settings as settings
import asfcycle.version as version
import asfcycle.wheel as wheel

_CHECKS: Final = {"pins": pins.check, "settings": settings.check, "version": version.check}


def main() -> None:
    args = _parser().parse_args()
    os.chdir(git.output("rev-parse", "--show-toplevel").strip())
    match args.command:
        case "release":
            phase.release()
        case "develop":
            phase.develop()
        case "check":
            errors = wheel.check(args.directory) if (args.check == "wheel") else _CHECKS[args.check]()
            if errors:
                sys.exit("\n".join(f"ERROR: {error}" for error in errors))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="asfcycle")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("release")
    commands.add_parser("develop")
    checks = commands.add_parser("check").add_subparsers(dest="check", required=True)
    for name in _CHECKS:
        checks.add_parser(name)
    checks.add_parser("wheel").add_argument("directory")
    return parser


if __name__ == "__main__":
    main()
