"""Import a reviewed Git baseline into the private destination, without deploying."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

DEST = "Thordadpool5413/TM_EMS_ChatGPT"
DEST_ID = 1486549685
SOURCE = "https://github.com/Thordadpool5413/replit_EMS_Fire_ChatGPT.git"
SOURCE_HEADS = "refs/remotes/baseline-source/"
SOURCE_TAGS = "refs/tags/baseline-source/"
CANDIDATE = "refs/heads/baseline/import-candidate"
SHA = re.compile(r"^[a-f0-9]{40}$")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def command(*args, env=None):
    return subprocess.check_output(args, env=env, text=True).strip()


def git(*args, env=None):
    return command("git", *args, env=env)


def validate_destination(repository, ref, event, metadata, origin):
    require(repository == DEST and ref == "refs/heads/main"
            and event == "workflow_dispatch", "Unexpected repository, branch or event.")
    require(metadata.get("id") == DEST_ID and metadata.get("full_name") == DEST,
            "Wrong destination identity.")
    require(metadata.get("private") is True and metadata.get("visibility") == "private",
            "Privacy gate: destination must be private. No import performed.")
    require(origin.rstrip("/") in (
        "https://github.com/" + DEST, "https://github.com/" + DEST + ".git"),
        "Unexpected origin push URL.")


def parse_refs(output):
    refs = {}
    for line in output.splitlines():
        sha, ref = line.split()
        require(SHA.fullmatch(sha) and ref.startswith("refs/"), "Invalid ref.")
        require(ref not in refs, "Duplicate ref.")
        refs[ref] = sha
    return refs


def plan_updates(expected, remote):
    changes = {}
    for ref, sha in expected.items():
        require(SHA.fullmatch(sha), "Invalid object ID.")
        require(ref.startswith(("refs/heads/legacy/", "refs/tags/legacy/"))
                or ref == CANDIDATE, "Ref outside import namespace.")
        if ref in remote:
            require(remote[ref] == sha, "Existing destination ref differs: " + ref)
        else:
            changes[ref] = sha
    return changes


def remote_refs():
    return parse_refs(git("ls-remote", "--refs", "origin"))


def main():
    revision, tree = os.environ["SOURCE_REVISION"], os.environ["SOURCE_TREE"]
    require(SHA.fullmatch(revision) and SHA.fullmatch(tree), "Pin exact source commit and tree.")
    def privacy_gate():
        validate_destination(
            os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_REF"),
            os.environ.get("GITHUB_EVENT_NAME"),
            json.loads(command("gh", "api", "repos/" + DEST)),
            git("remote", "get-url", "--push", "origin"))
    # The gate precedes every source fetch or destination write.
    privacy_gate()
    dest_head = git("rev-parse", "HEAD")
    require(dest_head == os.environ["GITHUB_SHA"], "Unexpected checkout.")
    require(remote_refs().get("refs/heads/main") == dest_head, "Destination main moved.")
    require(not git("status", "--porcelain"), "Destination checkout not clean.")
    # Public source is read only. Never send the destination credential to it.
    source_git = ["git", "-c", "http.https://github.com/.extraheader=",
                  "-c", "credential.helper=", "-c", "credential.interactive=never"]
    source_env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    before = parse_refs(command(*source_git, "ls-remote", "--refs", "--heads", "--tags",
                                SOURCE, env=source_env))
    require(before.get("refs/heads/main") == revision, "Source main differs from reviewed pin.")
    command(*source_git, "fetch", "--no-tags", "--no-recurse-submodules", SOURCE,
            "+refs/heads/*:" + SOURCE_HEADS + "*", "+refs/tags/*:" + SOURCE_TAGS + "*",
            env=source_env)
    heads = parse_refs(git("for-each-ref", "--format=%(objectname) %(refname)", SOURCE_HEADS))
    tags = parse_refs(git("for-each-ref", "--format=%(objectname) %(refname)", SOURCE_TAGS))
    fetched = {"refs/heads/" + k[len(SOURCE_HEADS):]: v for k, v in heads.items()}
    fetched.update({"refs/tags/" + k[len(SOURCE_TAGS):]: v for k, v in tags.items()})
    require(fetched == before, "Source refs changed or were not completely fetched.")
    require(git("rev-parse", revision + "^{tree}") == tree, "Source tree hash mismatch.")
    git("fsck", "--connectivity-only", "--no-reflogs")
    entries = subprocess.check_output(["git", "ls-tree", "-r", "-z", revision]).split(b"\0")
    entries = [x for x in entries if x]
    require(entries and not any(x.startswith(b"160000 ") for x in entries),
            "Submodule objects require separate verified migration.")
    # Refuse partial migrations of LFS-backed history. Ordinary Git files are preserved.
    git("lfs", "version")
    require(not git("lfs", "ls-files", "--all"), "LFS objects require separate verified migration.")
    stamp = git("show", "-s", "--format=%cI", revision)
    author = dict(os.environ, GIT_AUTHOR_NAME="Baseline migration",
                  GIT_AUTHOR_EMAIL="41898282+github-actions[bot]@users.noreply.github.com",
                  GIT_COMMITTER_NAME="Baseline migration",
                  GIT_COMMITTER_EMAIL="41898282+github-actions[bot]@users.noreply.github.com",
                  GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
    candidate = git("commit-tree", tree, "-p", dest_head, "-p", revision,
                    "-m", "Establish exact reviewed application baseline", env=author)
    require(git("rev-parse", candidate + "^{tree}") == tree, "Candidate tree mismatch.")
    expected = {"refs/heads/legacy/" + k[len(SOURCE_HEADS):]: v for k, v in heads.items()}
    expected.update({"refs/tags/legacy/" + k[len(SOURCE_TAGS):]: v for k, v in tags.items()})
    expected[CANDIDATE] = candidate
    # Only create absent refs, atomically. No main update or force overwrite.
    privacy_gate()
    remote = remote_refs()
    require(remote.get("refs/heads/main") == dest_head, "Destination main moved.")
    changes = plan_updates(expected, remote)
    if changes:
        leases = ["--force-with-lease=" + ref + ":" for ref in changes]
        refspecs = [sha + ":" + ref for ref, sha in changes.items()]
        git("push", "--atomic", *leases, "origin", *refspecs)
    actual = remote_refs()
    require(all(actual.get(ref) == sha for ref, sha in expected.items()),
            "Destination ref verification failed.")
    require(actual.get("refs/heads/main") == dest_head, "Destination main unexpectedly changed.")
    summary = (
        "Source commit: " + revision + "\nSource tree: " + tree
        + "\nCandidate: " + candidate + "\nTracked paths: " + str(len(entries))
        + "\nPreserved source branch heads: " + str(len(heads))
        + "\nPreserved source tags: " + str(len(tags))
        + "\nRemote refs verified. Main unchanged. Application tests, external data "
        + "and release verification remain separate gates.\n"
    )
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as out:
            out.write(summary)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.CalledProcessError, KeyError, ValueError) as exc:
        sys.exit("Baseline import stopped: " + str(exc))
