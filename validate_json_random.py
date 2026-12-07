#!/usr/bin/env python3
"""Validate local Albion JSON payloads and optionally repair invalid files."""

from __future__ import annotations

import json
import random
import re
import subprocess
import sys
import os
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

try:
    from fix_json_format import fix_json_string as repair_json_string
except ImportError:  # pragma: no cover - fallback for direct script execution in some envs
    repair_json_string = None


def get_all_json_files_from_github(owner: str, repo: str, branch: str = "main", server: str | None = None) -> list[str]:
    """Fetch a list of JSON filenames from the GitHub repository."""
    url = f"https://api.github.com/repos/{owner}/{repo}/contents/albion_data_dumps"
    if server:
        url += f"/{server}/formatted"

    try:
        with urlopen(url) as response:
            data = json.loads(response.read().decode("utf-8"))
        return [item["name"] for item in data if item.get("name", "").endswith(".json")]
    except (URLError, json.JSONDecodeError, KeyError, TypeError) as exc:
        print(f"[ERROR] Failed to fetch file list: {exc}")
        return []


def fetch_json_from_github(filename: str, owner: str, repo: str, branch: str = "main", server: str = "europe") -> tuple[str, bool]:
    """Fetch a specific JSON file from GitHub raw content."""
    url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/albion_data_dumps/{server}/formatted/{filename}"
    try:
        with urlopen(url) as response:
            return response.read().decode("utf-8"), True
    except URLError as exc:
        return f"Failed to fetch file: {exc}", False


def validate_json_content(content: str) -> tuple[bool, list[str]]:
    """Return whether the content is valid JSON and list any issues."""
    try:
        json.loads(content)
        return True, []
    except json.JSONDecodeError as exc:
        errors = [f"Line {exc.lineno}, Col {exc.colno}: {exc.msg}"]
        lines = content.splitlines()
        for index, line in enumerate(lines, 1):
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("//") or "//" in stripped:
                errors.append(f"Line {index}: Comments are not valid in JSON")
            if "'" in stripped:
                errors.append(f"Line {index}: Single quotes are not valid in JSON")
            if "NaN" in stripped or "Infinity" in stripped or "undefined" in stripped:
                errors.append(f"Line {index}: JavaScript literals are not valid in JSON")
            if re.search(r"[{\[,]\s*[A-Za-z_][A-Za-z0-9_]*\s*:", stripped):
                errors.append(f"Line {index}: Unquoted object keys are not valid in JSON")
        return False, list(dict.fromkeys(errors))
    except Exception as exc:  # pragma: no cover - defensive guard
        return False, [f"Error parsing JSON: {exc}"]


def parse_repo_input(repo_input: str) -> tuple[str | None, str | None]:
    repo_input = repo_input.strip()
    if "raw.githubusercontent.com" in repo_input:
        parts = repo_input.split("/")
        if len(parts) >= 5:
            return parts[3], parts[4]
    if "github.com" in repo_input:
        parts = repo_input.split("/")
        if len(parts) >= 5:
            return parts[3], parts[4].rstrip("/")
    if "/" in repo_input:
        parts = repo_input.split("/")
        if len(parts) == 2:
            return parts[0], parts[1]
    return None, None


def find_local_json_files(root: Path) -> list[Path]:
    """Return all JSON files under the repository's formatted data directories."""
    if root.is_file():
        return [root] if root.suffix.lower() == ".json" else []

    candidates = sorted(root.glob("albion_data_dumps/*/formatted/*.json"))
    if candidates:
        return candidates
    return sorted(root.glob("**/formatted/*.json"))


def attempt_json_repair(content: str) -> tuple[str, bool, list[str]]:
    """Return repaired JSON content if the built-in fixer can recover it."""
    if repair_json_string is None:
        return content, False, ["No repair engine available"]
    return repair_json_string(content)


def list_git_json_entries(root: Path, ref: str = "HEAD") -> list[tuple[str, str]]:
    """Return JSON blob IDs and paths from a Git ref without checking out their blobs."""
    result = subprocess.run(
        [
            "git",
            "ls-tree",
            "-r",
            "-z",
            "--full-tree",
            ref,
            "--",
            "albion_data_dumps",
        ],
        cwd=root,
        check=True,
        capture_output=True,
    )
    entries: list[tuple[str, str]] = []
    for raw_entry in result.stdout.split(b"\0"):
        if not raw_entry or b"\t" not in raw_entry:
            continue
        metadata, raw_path = raw_entry.split(b"\t", 1)
        fields = metadata.split()
        if len(fields) != 3 or fields[1] != b"blob":
            continue
        path = raw_path.decode("utf-8", errors="surrogateescape")
        if path.endswith(".json"):
            entries.append((fields[2].decode("ascii"), path))
    return entries


def get_changed_json_paths(root: Path, base_ref: str, head_ref: str) -> set[str]:
    """Return JSON paths changed between two Git refs."""
    result = subprocess.run(
        [
            "git",
            "diff",
            "--name-only",
            "-z",
            "--diff-filter=ACMR",
            base_ref,
            head_ref,
            "--",
            "albion_data_dumps",
        ],
        cwd=root,
        check=True,
        capture_output=True,
    )
    return {
        raw_path.decode("utf-8", errors="surrogateescape")
        for raw_path in result.stdout.split(b"\0")
        if raw_path.endswith(b".json")
    }


def iter_git_blobs(root: Path, entries: list[tuple[str, str]]):
    """Yield Git JSON blobs in batches without materializing the files."""
    if not entries:
        return

    process = subprocess.Popen(
        ["git", "cat-file", "--batch"],
        cwd=root,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    assert process.stdin is not None
    assert process.stdout is not None
    try:
        for object_id, path in entries:
            process.stdin.write(object_id.encode("ascii") + b"\n")
            process.stdin.flush()
            header = process.stdout.readline().decode("utf-8", errors="replace").split()
            if len(header) != 3 or header[1] != "blob":
                raise RuntimeError(f"Could not read Git blob for {path}: {' '.join(header)}")
            size = int(header[2])
            content = process.stdout.read(size)
            process.stdout.read(1)
            yield path, content.decode("utf-8")
    finally:
        process.stdin.close()
        if process.poll() is None:
            process.wait()
        if process.returncode:
            raise RuntimeError(f"git cat-file failed with exit code {process.returncode}")


def validate_git_files(
    root: Path,
    sample_size: int = 1000,
    base_ref: str | None = None,
    head_ref: str = "HEAD",
) -> int:
    """Validate a sample of JSON blobs, or only blobs changed in a pull request."""
    entries = list_git_json_entries(root, head_ref)
    changed_paths = None
    if base_ref:
        changed_paths = get_changed_json_paths(root, base_ref, head_ref)
        entries = [entry for entry in entries if entry[1] in changed_paths]
    elif sample_size > 0 and len(entries) > sample_size:
        run_id = os.getenv("GITHUB_RUN_ID", "local")
        entries = random.Random(run_id).sample(entries, sample_size)

    valid_count = 0
    invalid_paths: list[str] = []
    for path, content in iter_git_blobs(root, entries):
        is_valid, errors = validate_json_content(content)
        if is_valid:
            valid_count += 1
            continue

        invalid_paths.append(path)
        print(f"[ERROR] {path}")
        for error in errors[:5]:
            print(f"  - {error}")

    total_files = len(entries)
    mode = "changed" if changed_paths is not None else "sampled"
    print(
        f"[SUMMARY] Valid: {valid_count}/{total_files}; "
        f"Invalid: {len(invalid_paths)}; Mode: {mode}"
    )
    return 1 if invalid_paths else 0


def validate_local_files(root: Path, fix_invalid: bool = False) -> int:
    """Validate every JSON file under the repo's formatted output directories."""
    files = find_local_json_files(root)
    if not files:
        print("[INFO] No JSON files found under albion_data_dumps/*/formatted")
        return 0

    valid_count = 0
    invalid_files: list[Path] = []
    for file_path in files:
        try:
            content = file_path.read_text(encoding="utf-8")
        except Exception as exc:
            print(f"[ERROR] {file_path}: {exc}")
            invalid_files.append(file_path)
            continue

        is_valid, errors = validate_json_content(content)
        if is_valid:
            valid_count += 1
            print(f"[OK] {file_path}")
            continue

        print(f"[ERROR] {file_path}")
        if fix_invalid:
            fixed_content, repaired_valid, fixes = attempt_json_repair(content)
            if repaired_valid:
                try:
                    file_path.write_text(fixed_content, encoding="utf-8")
                    print(f"[FIXED] {file_path}")
                    for fix in fixes[:5]:
                        print(f"  - {fix}")
                    valid_count += 1
                    continue
                except Exception as exc:
                    print(f"[ERROR] Could not save repaired file {file_path}: {exc}")
            else:
                print("  - Repair attempt failed")

        for error in errors[:5]:
            print(f"  - {error}")
        if len(errors) > 5:
            print(f"  - ... and {len(errors) - 5} more error(s)")
        invalid_files.append(file_path)

    total_files = len(files)
    print(f"[SUMMARY] Valid: {valid_count}/{total_files}; Invalid: {len(invalid_files)}")
    return 1 if invalid_files else 0


def main() -> int:
    if len(sys.argv) > 1:
        user_input = sys.argv[1]
    else:
        print("Enter GitHub repo (format: owner/repo) OR local file path")
        print("Examples:")
        print("  dog-debug/albion_price_history")
        print("  ./albion_data_dumps/europe/formatted/T4_BAG.json")
        print(r"  C:\path\to\file.json")
        user_input = input("Repo/File: ").strip()

    all_mode = "--all" in sys.argv
    fix_mode = "--fix" in sys.argv
    git_sample_index = sys.argv.index("--git-sample") if "--git-sample" in sys.argv else None
    git_changed_index = sys.argv.index("--git-changed-from") if "--git-changed-from" in sys.argv else None

    if git_sample_index is not None or git_changed_index is not None:
        root_path = Path(user_input).resolve()
        try:
            if git_changed_index is not None:
                if git_changed_index + 2 >= len(sys.argv):
                    print("[ERROR] --git-changed-from requires base and head Git refs")
                    return 1
                return validate_git_files(
                    root_path,
                    base_ref=sys.argv[git_changed_index + 1],
                    head_ref=sys.argv[git_changed_index + 2],
                )

            if git_sample_index + 1 >= len(sys.argv):
                print("[ERROR] --git-sample requires a sample size")
                return 1
            return validate_git_files(root_path, sample_size=int(sys.argv[git_sample_index + 1]))
        except (OSError, subprocess.CalledProcessError, RuntimeError, ValueError) as exc:
            print(f"[ERROR] Git validation failed: {exc}")
            return 1

    if user_input.startswith(".") or user_input.startswith("/") or user_input.startswith("\\") or ":\\" in user_input or "albion_data_dumps" in user_input or user_input == ".":
        root_path = Path(user_input)
        if not root_path.exists():
            print(f"[ERROR] Path not found: {root_path}")
            return 1

        if root_path.is_dir():
            if all_mode or user_input in {".", "./", ".\\"}:
                print(f"[INFO] Validating all JSON files under {root_path}")
                if fix_mode:
                    print("[INFO] Repairing invalid JSON files in place")
                return validate_local_files(root_path, fix_invalid=fix_mode)
            print(f"[ERROR] Directory mode requires --all: {root_path}")
            return 1

        if root_path.is_file():
            content = root_path.read_text(encoding="utf-8")
            is_valid, errors = validate_json_content(content)
            if is_valid:
                print("[OK] Valid JSON - File is properly formatted!")
                return 0
            print(f"[ERROR] Invalid JSON file: {root_path}")
            if fix_mode:
                fixed_content, repaired_valid, fixes = attempt_json_repair(content)
                if repaired_valid:
                    root_path.write_text(fixed_content, encoding="utf-8")
                    print(f"[FIXED] {root_path}")
                    return 0
            for error in errors[:5]:
                print(f"  - {error}")
            return 1

    owner, repo = parse_repo_input(user_input)
    if not owner or not repo:
        print(f"[ERROR] Invalid input: {user_input}")
        print("  Expected: owner/repo, GitHub URL, or local file path")
        return 1

    branch = "main"
    server = "europe"
    filename = None
    random_mode = False
    args = sys.argv[2:]
    index = 0
    while index < len(args):
        if args[index] == "--random":
            random_mode = True
            index += 1
        elif args[index] == "--filename" and index + 1 < len(args):
            filename = args[index + 1]
            if not filename.endswith(".json"):
                filename += ".json"
            index += 2
        elif args[index] == "--branch" and index + 1 < len(args):
            branch = args[index + 1]
            index += 2
        elif args[index] == "--server" and index + 1 < len(args):
            server = args[index + 1]
            index += 2
        else:
            index += 1

    if not filename and not random_mode:
        random_mode = True

    if random_mode:
        json_files = get_all_json_files_from_github(owner, repo, branch, server)
        if not json_files:
            print("[ERROR] No JSON files found in repository")
            return 1
        filename = random.choice(json_files)
        print(f"[INFO] Randomly selected: {filename}")
    else:
        print(f"[INFO] Using filename: {filename}")

    content, success = fetch_json_from_github(filename, owner, repo, branch, server)
    if not success:
        print(f"[ERROR] {content}")
        return 1

    is_valid, errors = validate_json_content(content)
    if is_valid:
        print("[OK] Valid JSON - File is properly formatted!")
        return 0

    print("\nValidating JSON format...")
    if fix_mode:
        fixed_content, repaired_valid, fixes = attempt_json_repair(content)
        if repaired_valid:
            print("[OK] File repaired and is now valid JSON.")
            for fix in fixes[:5]:
                print(f"  - {fix}")
            return 0
    for error in errors[:5]:
        print(f"  - {error}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())