#!/usr/bin/env python3
"""Read the Gradle version and enforce the version scheme used by UpdateRepository."""
import argparse
from pathlib import Path
import re

GRADLE = Path(__file__).resolve().parents[1] / "app/build.gradle"
NAME = re.compile(r'(?m)^(\s*versionName\s*=\s*)"([^"]+)"[ \t]*$')
CODE = re.compile(r"(?m)^(\s*versionCode\s*=\s*)(\d+)[ \t]*$")


def version_code(name):
    match = re.fullmatch(r"(0|[1-9]\d{0,4})\.(0|[1-9]\d?)\.(0|[1-9]\d?)-private", name, re.ASCII)
    if not match:
        raise ValueError("expected X.Y.Z-private (minor and patch must be 0–99)")
    major, minor, patch = map(int, match.groups())
    return major * 10000 + minor * 100 + patch


def read_version(text):
    names, codes = NAME.findall(text), CODE.findall(text)
    if len(names) != 1 or len(codes) != 1:
        raise ValueError("expected one literal versionName and versionCode in app/build.gradle")
    name, code = names[0][1], int(codes[0][1])
    if code < 1 or code != version_code(name):
        raise ValueError("versionCode does not match the in-app update scheme")
    return name, code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--set", dest="new")
    mode.add_argument("--github-output", type=Path)
    parser.add_argument("--keep-code", action="store_true")
    args = parser.parse_args()
    text = GRADLE.read_text(encoding="utf-8")
    name, code = read_version(text)
    if args.new:
        new_code = version_code(args.new)
        if args.keep_code and new_code != code:
            parser.error("keeping versionCode would break in-app updates")
        if new_code < code:
            parser.error("refusing a version downgrade")
        if new_code != code:
            updated = NAME.sub(lambda m: m[1] + '"' + args.new + '"', text)
            updated = CODE.sub(lambda m: m[1] + str(new_code), updated)
            read_version(updated)
            GRADLE.write_text(updated, encoding="utf-8")
        name = args.new
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as output:
            print(f"tag=v{name}\nstem=ImmichTV-{name}-{code}", file=output)
    else:
        print(name)


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
