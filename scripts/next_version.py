"""Print the version to release for the current commit, based on the last vX.Y.Z git tag."""

import re
import subprocess

FIRST_VERSION = "0.1.0"
TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
BREAKING = re.compile(r"\A\w+(\([^)]*\))?!:|^BREAKING[ -]CHANGE:", re.MULTILINE)
FEATURE = re.compile(r"feat(\([^)]*\))?:")


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def versions(*tag_filter):
    matches = (TAG.fullmatch(tag) for tag in git("tag", *tag_filter).split())
    return [tuple(map(int, match.groups())) for match in matches if match]


def next_version():
    # A re-run of a commit that is already released keeps its version
    if released := versions("--points-at", "HEAD"):
        return "%d.%d.%d" % max(released)

    previous = versions("--merged", "HEAD")
    if not previous:
        return FIRST_VERSION

    major, minor, patch = max(previous)
    log = git("log", "-z", "--format=%B", f"v{major}.{minor}.{patch}..HEAD")
    messages = log.split("\0")
    if any(BREAKING.search(message) for message in messages):
        return f"{major + 1}.0.0"
    if any(FEATURE.match(message) for message in messages):
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


if __name__ == "__main__":
    print(next_version())
