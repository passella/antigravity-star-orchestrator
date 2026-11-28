#!/usr/bin/env python3
from __future__ import annotations

import argparse
import contextlib
from dataclasses import dataclass
import io
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import stat
import subprocess
import sys
from typing import Protocol, Sequence

DEFAULT_MAX_DIFF_LINES = 400
DEFAULT_GIT_TIMEOUT_SECONDS = 15.0
MAX_MANIFEST_BYTES = 1_048_576
DIFF_PATH_CHUNK_SIZE = 200
VALID_MODES = ("staged", "unstaged", "auto")

SEMVER_TAG_RE = re.compile(
    r"^v?(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)
README_I18N_RE = re.compile(r"^README\.([^/]+)\.md$")
HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
GO_MODULE_RE = re.compile(r"(?m)^\s*module\s+(\S+)")
GO_VERSION_RE = re.compile(r"(?m)^\s*go\s+(\S+)")
GRADLE_VERSION_RE = re.compile(r"""(?m)^\s*version\s*=\s*["']([^"']+)["']""")
GRADLE_GROUP_RE = re.compile(r"""(?m)^\s*group\s*=\s*["']([^"']+)["']""")
GRADLE_ROOT_NAME_RE = re.compile(r"""(?m)^\s*rootProject\.name\s*=\s*["']([^"']+)["']""")

_C_ESCAPE_MAP: dict[str, int] = {
    "a": 7,
    "b": 8,
    "t": 9,
    "n": 10,
    "v": 11,
    "f": 12,
    "r": 13,
    '"': 34,
    "\\": 92,
}
_OCTAL_DIGITS = frozenset("01234567")

LOCKFILE_NAMES = frozenset(
    {
        "package-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "Cargo.lock",
        "uv.lock",
        "poetry.lock",
        "go.sum",
        "flake.lock",
        "composer.lock",
    }
)

MANIFEST_FILENAMES = (
    "package.json",
    "pyproject.toml",
    "Cargo.toml",
    "go.mod",
    "pom.xml",
    "build.gradle.kts",
    "composer.json",
)

SECRET_RULES: tuple[tuple[str, re.Pattern[str], int], ...] = (
    (
        "private_key",
        re.compile(r"(?:-----)?\bBEGIN (?:[A-Z0-9_-]+\s+)*PRIVATE KEY\b(?:-----)?"),
        0,
    ),
    (
        "aws_access_key",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        0,
    ),
    (
        "github_token",
        re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{30,}\b"),
        0,
    ),
    (
        "openai_key",
        re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b"),
        0,
    ),
    (
        "google_api_key",
        re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
        0,
    ),
    (
        "slack_token",
        re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b"),
        0,
    ),
    (
        "jwt_token",
        re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
        0,
    ),
    (
        "bearer_token",
        re.compile(r"(?i)\bBearer\s+([A-Za-z0-9._~+/=-]{16,})"),
        1,
    ),
    (
        "hardcoded_password",
        re.compile(
            r"""(?i)(?:["']?(?:password|passwd|pwd|secret|api_key|apikey)["']?\s*[:=]\s*["']([^"'\r\n]+)["'])"""
        ),
        1,
    ),
)

SECRET_PREFILTER_RE = re.compile(
    r"PRIVATE KEY|AKIA|gh[pousr]_|sk-|AIza|xox[baprs]-|eyJ|bearer|password|passwd|pwd|secret|api_?key",
    re.IGNORECASE,
)


class GitContextError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True, slots=True)
class GitCommandResult:
    returncode: int
    stdout: bytes
    stderr: bytes


@dataclass(frozen=True, slots=True)
class HeadInfo:
    sha: str | None
    subject: str | None

    def to_dict(self) -> dict[str, object]:
        return {"sha": self.sha, "subject": self.subject}


@dataclass(frozen=True, slots=True)
class ManifestInfo:
    file: str
    kind: str
    name: str | None
    version: str | None
    extra: tuple[tuple[str, str], ...] = ()

    def to_dict(self) -> dict[str, object]:
        data: dict[str, object] = {
            "file": self.file,
            "kind": self.kind,
            "name": self.name,
            "version": self.version,
        }
        if self.extra:
            data["extra"] = dict(self.extra)
        return data


@dataclass(frozen=True, slots=True)
class StatusEntry:
    code: str
    path: str
    orig_path: str | None = None
    reason: str | None = None

    def to_dict(self) -> dict[str, object]:
        data: dict[str, object] = {"code": self.code, "path": self.path}
        if self.orig_path is not None:
            data["orig_path"] = self.orig_path
        if self.reason is not None:
            data["reason"] = self.reason
        return data


@dataclass(frozen=True, slots=True)
class RepoStatus:
    staged: tuple[StatusEntry, ...]
    unstaged: tuple[StatusEntry, ...]
    untracked: tuple[StatusEntry, ...]
    anomalous: tuple[StatusEntry, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "staged": [item.to_dict() for item in self.staged],
            "unstaged": [item.to_dict() for item in self.unstaged],
            "untracked": [item.to_dict() for item in self.untracked],
            "anomalous": [item.to_dict() for item in self.anomalous],
        }


@dataclass(frozen=True, slots=True)
class NumStatEntry:
    path: str
    orig_path: str | None
    added: int | None
    deleted: int | None
    is_binary: bool


@dataclass(frozen=True, slots=True)
class SecretFinding:
    scope: str
    file: str
    line: int
    secret_type: str
    masked_match: str

    def to_dict(self) -> dict[str, object]:
        return {
            "scope": self.scope,
            "file": self.file,
            "line": self.line,
            "type": self.secret_type,
            "masked_match": self.masked_match,
        }


@dataclass(frozen=True, slots=True)
class FileDiffReport:
    path: str
    stat: str
    stat_only: bool
    stat_only_reason: str | None
    truncated: bool
    total_lines: int
    shown_lines: int
    header: str
    body: str

    def to_dict(self) -> dict[str, object]:
        return {
            "path": self.path,
            "stat": self.stat,
            "stat_only": self.stat_only,
            "stat_only_reason": self.stat_only_reason,
            "truncated": self.truncated,
            "total_lines": self.total_lines,
            "shown_lines": self.shown_lines,
            "header": self.header,
            "body": self.body,
        }


@dataclass(frozen=True, slots=True)
class DiffSection:
    scope: str
    stat_summary: str
    files: tuple[FileDiffReport, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "scope": self.scope,
            "stat_summary": self.stat_summary,
            "files": [item.to_dict() for item in self.files],
        }


@dataclass(frozen=True, slots=True)
class CommitContextReport:
    ok: bool
    repo: str
    requested_mode: str
    resolved_mode: str
    branch: str
    head: HeadInfo
    recent_semver_tags: tuple[str, ...]
    manifests: tuple[ManifestInfo, ...]
    status: RepoStatus
    diffs: tuple[DiffSection, ...]
    secret_findings: tuple[SecretFinding, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "ok": self.ok,
            "repo": self.repo,
            "requested_mode": self.requested_mode,
            "resolved_mode": self.resolved_mode,
            "branch": self.branch,
            "head": self.head.to_dict(),
            "recent_semver_tags": list(self.recent_semver_tags),
            "manifests": [item.to_dict() for item in self.manifests],
            "status": self.status.to_dict(),
            "diffs": [item.to_dict() for item in self.diffs],
            "secret_findings": [item.to_dict() for item in self.secret_findings],
            "warnings": list(self.warnings),
        }


class GitCommandPort(Protocol):
    def run_git(self, repo_root: Path, args: Sequence[str]) -> GitCommandResult: ...


class FileSystemPort(Protocol):
    def resolve_dir(self, raw_path: str) -> Path: ...
    def read_root_file_if_regular(
        self, repo_root: Path, filename: str, max_bytes: int = MAX_MANIFEST_BYTES
    ) -> str | None: ...
    def read_rel_bytes_if_regular(
        self, repo_root: Path, rel_path: str, max_bytes: int = MAX_MANIFEST_BYTES
    ) -> bytes | None: ...


class SubprocessGitAdapter:
    def __init__(self, timeout_seconds: float = DEFAULT_GIT_TIMEOUT_SECONDS) -> None:
        self._timeout = timeout_seconds

    def run_git(self, repo_root: Path, args: Sequence[str]) -> GitCommandResult:
        cmd = [
            "git",
            "--no-optional-locks",
            "--literal-pathspecs",
            "-c",
            "core.quotePath=false",
            "-c",
            "core.fsmonitor=false",
            "-c",
            "diff.mnemonicPrefix=false",
            "-c",
            "diff.noprefix=false",
            "-C",
            str(repo_root),
            *args,
        ]
        env = dict(os.environ)
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["LC_ALL"] = "C"
        try:
            proc = subprocess.run(
                cmd,
                shell=False,
                capture_output=True,
                check=False,
                timeout=self._timeout,
                env=env,
            )
        except FileNotFoundError as exc:
            raise GitContextError("GIT_NOT_FOUND", "git executable was not found in PATH.") from exc
        except subprocess.TimeoutExpired as exc:
            raise GitContextError("GIT_TIMEOUT", f"git command timed out: {' '.join(args[:3])}") from exc
        return GitCommandResult(
            returncode=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
        )


class LocalFileSystemAdapter:
    def resolve_dir(self, raw_path: str) -> Path:
        if not isinstance(raw_path, str) or not raw_path.strip():
            raise GitContextError("INVALID_REPO", "Repository path must not be empty.")
        if "\x00" in raw_path:
            raise GitContextError("INVALID_REPO", "Repository path must not contain NUL bytes.")
        candidate = Path(os.path.expanduser(raw_path.strip()))
        try:
            resolved = candidate.resolve(strict=True)
        except FileNotFoundError as exc:
            raise GitContextError("REPO_NOT_FOUND", f"Repository path does not exist: {raw_path}") from exc
        except OSError as exc:
            raise GitContextError("INVALID_REPO", f"Cannot access repository path: {exc}") from exc
        if not resolved.is_dir():
            raise GitContextError("NOT_A_DIRECTORY", f"Repository path is not a directory: {resolved}")
        return resolved

    def read_rel_bytes_if_regular(
        self, repo_root: Path, rel_path: str, max_bytes: int = MAX_MANIFEST_BYTES
    ) -> bytes | None:
        if not rel_path or "\\" in rel_path or "\x00" in rel_path or rel_path.startswith("/"):
            return None
        parts = rel_path.split("/")
        if any(part in ("", ".", "..") for part in parts):
            return None
        dir_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
        file_flags = (
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_NONBLOCK", 0)
        )
        try:
            cur_fd = os.open(repo_root, dir_flags & ~getattr(os, "O_NOFOLLOW", 0))
        except OSError:
            return None
        try:
            for part in parts[:-1]:
                next_fd = os.open(part, dir_flags, dir_fd=cur_fd)
                os.close(cur_fd)
                cur_fd = next_fd
            file_fd = os.open(parts[-1], file_flags, dir_fd=cur_fd)
        except OSError:
            os.close(cur_fd)
            return None
        os.close(cur_fd)
        try:
            with os.fdopen(file_fd, "rb") as handle:
                st = os.fstat(handle.fileno())
                if not stat.S_ISREG(st.st_mode) or st.st_size > max_bytes:
                    return None
                raw = handle.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    return None
                return raw
        except OSError:
            return None

    def read_root_file_if_regular(
        self, repo_root: Path, filename: str, max_bytes: int = MAX_MANIFEST_BYTES
    ) -> str | None:
        if "/" in filename or "\\" in filename or "\x00" in filename:
            return None
        raw = self.read_rel_bytes_if_regular(repo_root, filename, max_bytes=max_bytes)
        if raw is None:
            return None
        return raw.decode("utf-8", errors="replace")


def validate_file_filters(raw_files: Sequence[str] | None) -> tuple[str, ...]:
    if not raw_files:
        return ()
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in raw_files:
        if not isinstance(raw, str) or not raw or not raw.strip():
            raise GitContextError("INVALID_ARGUMENT", "File filter entries must not be empty.")
        if "\x00" in raw or "\n" in raw or "\r" in raw:
            raise GitContextError("INVALID_ARGUMENT", "File filter contains forbidden control characters.")
        if raw.startswith("/") or raw.startswith("~"):
            raise GitContextError("INVALID_ARGUMENT", f"File filter must be repo-relative: {raw}")
        parts = raw.split("/")
        if ".." in parts:
            raise GitContextError("INVALID_ARGUMENT", f"File filter must not traverse parent '..': {raw}")
        norm = posixpath.normpath(raw)
        if norm in ("", ".") or norm.startswith("/") or norm.startswith(".."):
            raise GitContextError("INVALID_ARGUMENT", f"Invalid file filter: {raw}")
        if norm not in seen:
            seen.add(norm)
            cleaned.append(norm)
    return tuple(cleaned)


def matches_file_filters(path: str, file_filters: Sequence[str]) -> bool:
    if not file_filters:
        return True
    for filt in file_filters:
        if path == filt or path.startswith(filt.rstrip("/") + "/"):
            return True
    return False


def parse_branch_header(header_line: str) -> str:
    text = header_line[3:] if header_line.startswith("## ") else header_line
    if text.startswith("No commits yet on "):
        return text[len("No commits yet on ") :].strip()
    if text.startswith("Initial commit on "):
        return text[len("Initial commit on ") :].strip()
    if text.startswith("HEAD (no branch)"):
        return "HEAD (detached)"
    if "..." in text:
        return text.split("...", 1)[0].strip()
    if " " in text:
        return text.split(" ", 1)[0].strip()
    return text.strip() or "HEAD"


def parse_porcelain_status_z(
    raw_stdout: bytes,
    file_filters: Sequence[str] = (),
) -> tuple[str, RepoStatus]:
    tokens = raw_stdout.split(b"\x00")
    branch = "HEAD"
    staged: list[StatusEntry] = []
    unstaged: list[StatusEntry] = []
    untracked: list[StatusEntry] = []
    anomalous: list[StatusEntry] = []

    idx = 0
    total = len(tokens)
    while idx < total:
        token = tokens[idx]
        idx += 1
        if not token:
            continue
        rec = token.decode("utf-8", errors="replace")
        if rec.startswith("## "):
            branch = parse_branch_header(rec)
            continue
        if len(rec) < 4 or rec[2] != " ":
            continue
        x = rec[0]
        y = rec[1]
        path = rec[3:]
        orig_path: str | None = None
        if x in ("R", "C") or y in ("R", "C"):
            if idx < total and tokens[idx]:
                orig_path = tokens[idx].decode("utf-8", errors="replace")
                idx += 1

        if file_filters and not (
            matches_file_filters(path, file_filters)
            or (orig_path is not None and matches_file_filters(orig_path, file_filters))
        ):
            continue

        code = f"{x}{y}"
        if x == "?" and y == "?":
            untracked.append(StatusEntry(code=code, path=path))
            continue
        if x == "!" and y == "!":
            continue
        if x == "U" or y == "U" or (x == "D" and y == "D") or (x == "A" and y == "A"):
            anomalous.append(
                StatusEntry(
                    code=code,
                    path=path,
                    orig_path=orig_path,
                    reason="unmerged_conflict",
                )
            )
            continue
        if x in ("A", "M", "R", "C", "T") and y == "D":
            anomalous.append(
                StatusEntry(
                    code=code,
                    path=path,
                    orig_path=orig_path,
                    reason="staged_deleted_in_worktree",
                )
            )
            continue
        if x in ("M", "A", "D", "R", "C", "T"):
            staged.append(StatusEntry(code=code, path=path, orig_path=orig_path))
        if y in ("M", "D", "T", "A"):
            unstaged.append(StatusEntry(code=code, path=path, orig_path=orig_path))

    return branch, RepoStatus(
        staged=tuple(staged),
        unstaged=tuple(unstaged),
        untracked=tuple(untracked),
        anomalous=tuple(anomalous),
    )


def parse_semver_tags(raw_stdout: bytes, limit: int = 5) -> tuple[str, ...]:
    tags: list[str] = []
    text = raw_stdout.decode("utf-8", errors="replace")
    for line in text.split("\n"):
        tag = line.rstrip("\r").strip()
        if tag and SEMVER_TAG_RE.match(tag):
            tags.append(tag)
            if len(tags) >= limit:
                break
    return tuple(tags)


def parse_numstat_z(raw_stdout: bytes) -> list[NumStatEntry]:
    tokens = raw_stdout.split(b"\x00")
    entries: list[NumStatEntry] = []
    idx = 0
    total = len(tokens)
    while idx < total:
        token = tokens[idx]
        idx += 1
        if not token:
            continue
        text = token.decode("utf-8", errors="replace")
        parts = text.split("\t", 2)
        if len(parts) != 3:
            continue
        raw_added, raw_deleted, raw_path = parts
        orig_path: str | None = None
        if raw_path == "":
            if idx + 1 < total:
                orig_path = tokens[idx].decode("utf-8", errors="replace")
                path = tokens[idx + 1].decode("utf-8", errors="replace")
                idx += 2
            else:
                continue
        else:
            path = raw_path
        is_binary = raw_added == "-" and raw_deleted == "-"
        added = None if is_binary else int(raw_added)
        deleted = None if is_binary else int(raw_deleted)
        entries.append(
            NumStatEntry(
                path=path,
                orig_path=orig_path,
                added=added,
                deleted=deleted,
                is_binary=is_binary,
            )
        )
    return entries


def parse_stat_lines(raw_stdout: bytes) -> tuple[dict[str, str], str]:
    text = raw_stdout.decode("utf-8", errors="replace")
    lines = text.split("\n")
    per_file: dict[str, str] = {}
    summary_parts: list[str] = []
    for raw_line in lines:
        line = raw_line[:-1] if raw_line.endswith("\r") else raw_line
        stripped = line.strip()
        if not stripped:
            continue
        if "|" in line:
            left = line.split("|", 1)[0].strip()
            per_file[left] = stripped
        else:
            summary_parts.append(stripped)
    return per_file, " | ".join(summary_parts)


def format_numstat_line(entry: NumStatEntry) -> str:
    label = f"{entry.orig_path} -> {entry.path}" if entry.orig_path else entry.path
    if entry.is_binary:
        return f"{label} | Bin"
    return f"{label} | +{entry.added}/-{entry.deleted}"


def is_readme_i18n_with_primary(path: str, scope_paths: set[str]) -> bool:
    posix_path = PurePosixPath(path)
    if not README_I18N_RE.match(posix_path.name):
        return False
    primary_sibling = (
        "README.md"
        if str(posix_path.parent) == "."
        else f"{posix_path.parent.as_posix()}/README.md"
    )
    return primary_sibling in scope_paths or "README.md" in scope_paths


def mask_secret_value(raw: str) -> str:
    if len(raw) <= 10:
        return "***"
    if "PRIVATE KEY" in raw:
        return "-----BEGIN *** PRIVATE KEY-----"
    return f"{raw[:4]}***{raw[-2:]}"


def _find_secret_matches(line_text: str) -> list[tuple[int, int, str, str]]:
    if not SECRET_PREFILTER_RE.search(line_text):
        return []
    matches: list[tuple[int, int, str, str]] = []
    seen_spans: list[tuple[int, int]] = []
    for secret_type, pattern, group_idx in SECRET_RULES:
        for match in pattern.finditer(line_text):
            start, end = match.span(group_idx)
            if any(start < prev_end and prev_start < end for prev_start, prev_end in seen_spans):
                continue
            seen_spans.append((start, end))
            matches.append((start, end, secret_type, match.group(group_idx)))
    return matches


def scan_diff_line_for_secrets(
    scope: str,
    file_path: str,
    line_no: int,
    line_text: str,
) -> list[SecretFinding]:
    return [
        SecretFinding(
            scope=scope,
            file=file_path,
            line=line_no,
            secret_type=secret_type,
            masked_match=mask_secret_value(raw_secret),
        )
        for _, _, secret_type, raw_secret in _find_secret_matches(line_text)
    ]


def redact_diff_line(line: str) -> str:
    if not line or line[0] not in ("+", "-", " "):
        return line
    prefix = line[0]
    content = line[1:]
    matches = _find_secret_matches(content)
    if not matches:
        return line
    out: list[str] = [prefix]
    cursor = 0
    for start, end, _, raw_secret in sorted(matches, key=lambda item: item[0]):
        out.append(content[cursor:start])
        out.append(mask_secret_value(raw_secret))
        cursor = end
    out.append(content[cursor:])
    return "".join(out)


def redact_hunk_lines(body_lines: Sequence[str]) -> list[str]:
    redacted: list[str] = []
    in_hunk = False
    for line in body_lines:
        if line.startswith("@@ "):
            in_hunk = True
            redacted.append(line)
            continue
        if in_hunk:
            redacted.append(redact_diff_line(line))
        else:
            redacted.append(line)
    return redacted


def unquote_git_c_path(raw: str) -> str:
    candidate = raw.rstrip("\r")
    if candidate.startswith('"') and candidate.endswith('"\t'):
        candidate = candidate[:-1]
    if len(candidate) < 2 or candidate[0] != '"' or candidate[-1] != '"':
        return raw
    inner = candidate[1:-1]
    buf = bytearray()
    idx = 0
    length = len(inner)
    while idx < length:
        ch = inner[idx]
        if ch != "\\":
            buf.extend(ch.encode("utf-8"))
            idx += 1
            continue
        idx += 1
        if idx >= length:
            buf.extend(b"\\")
            break
        esc = inner[idx]
        if esc in _C_ESCAPE_MAP:
            buf.append(_C_ESCAPE_MAP[esc])
            idx += 1
        elif (
            esc in _OCTAL_DIGITS
            and idx + 2 < length
            and inner[idx + 1] in _OCTAL_DIGITS
            and inner[idx + 2] in _OCTAL_DIGITS
        ):
            buf.append(int(inner[idx : idx + 3], 8))
            idx += 3
        else:
            buf.extend(esc.encode("utf-8"))
            idx += 1
    return buf.decode("utf-8", errors="replace")


def _strip_git_prefix(raw_token: str, expected_prefix: str) -> str:
    cleaned = unquote_git_c_path(raw_token.rstrip("\r"))
    if cleaned.startswith(expected_prefix):
        return cleaned[len(expected_prefix) :]
    return cleaned


def _extract_path_from_diff_header(header_lines: Sequence[str], known_paths: set[str]) -> str:
    plus_path: str | None = None
    minus_path: str | None = None
    rename_to: str | None = None
    for line in header_lines:
        if line.startswith("+++ ") and not line.startswith("+++ /dev/null"):
            plus_path = _strip_git_prefix(line[4:], "b/")
        elif line.startswith("--- ") and not line.startswith("--- /dev/null"):
            minus_path = _strip_git_prefix(line[4:], "a/")
        elif line.startswith("rename to "):
            rename_to = unquote_git_c_path(line[len("rename to ") :])
    for candidate in (plus_path, rename_to, minus_path):
        if candidate is not None:
            return candidate
    first = header_lines[0] if header_lines else ""
    if first.startswith("diff --git "):
        rest = first[len("diff --git ") :]
        for known in sorted(known_paths, key=len, reverse=True):
            if rest.endswith(f" b/{known}"):
                return known
            if rest.endswith('"') and ' "' in rest:
                tail_quoted = rest[rest.rfind(' "') + 1 :]
                if _strip_git_prefix(tail_quoted, "b/") == known:
                    return known
        if " b/" in rest:
            return _strip_git_prefix(rest.split(" b/", 1)[1], "")
    return first


def split_unified_diff_by_file(
    raw_diff: str,
    known_paths: set[str],
) -> list[tuple[str, list[str], list[str]]]:
    if not raw_diff:
        return []
    trimmed = raw_diff[:-1] if raw_diff.endswith("\n") else raw_diff
    lines = trimmed.split("\n")
    sections: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if line.startswith("diff --git "):
            if current:
                sections.append(current)
            current = [line]
        elif current:
            current.append(line)
    if current:
        sections.append(current)

    parsed: list[tuple[str, list[str], list[str]]] = []
    for sec_lines in sections:
        split_idx = len(sec_lines)
        for idx, line in enumerate(sec_lines):
            if line.startswith("@@ ") or line.startswith("GIT binary patch") or line.startswith("Binary files "):
                split_idx = idx
                break
        header_lines = sec_lines[:split_idx]
        body_lines = sec_lines[split_idx:]
        file_path = _extract_path_from_diff_header(header_lines, known_paths)
        parsed.append((file_path, header_lines, body_lines))
    return parsed


def scan_and_redact_section(
    scope: str,
    file_path: str,
    body_lines: list[str],
) -> tuple[list[SecretFinding], list[str]]:
    if not body_lines:
        return [], body_lines
    joined = "\n".join(body_lines)
    candidate_indices: set[int] = set()
    last_pos = 0
    line_acc = 0
    for pre_match in SECRET_PREFILTER_RE.finditer(joined):
        pos = pre_match.start()
        line_acc += joined.count("\n", last_pos, pos)
        last_pos = pos
        candidate_indices.add(line_acc)
    if not candidate_indices:
        return [], body_lines
    findings: list[SecretFinding] = []
    redacted: list[str] = []
    current_line = 1
    in_hunk = False
    for idx, line in enumerate(body_lines):
        if line.startswith("@@ "):
            m = HUNK_HEADER_RE.match(line)
            if m:
                current_line = int(m.group(1))
                in_hunk = True
            redacted.append(line)
            continue
        if not in_hunk or not line or line[0] not in ("+", "-", " "):
            redacted.append(line)
            continue
        prefix = line[0]
        content = line[1:]
        matches = _find_secret_matches(content) if idx in candidate_indices else []
        if prefix == "+":
            for _, _, secret_type, raw_secret in matches:
                findings.append(
                    SecretFinding(
                        scope=scope,
                        file=file_path,
                        line=current_line,
                        secret_type=secret_type,
                        masked_match=mask_secret_value(raw_secret),
                    )
                )
            current_line += 1
        elif prefix == " ":
            current_line += 1
        if not matches:
            redacted.append(line)
            continue
        out: list[str] = [prefix]
        cursor = 0
        for start, end, _, raw_secret in sorted(matches, key=lambda item: item[0]):
            out.append(content[cursor:start])
            out.append(mask_secret_value(raw_secret))
            cursor = end
        out.append(content[cursor:])
        redacted.append("".join(out))
    return findings, redacted


def scan_section_secrets(
    scope: str,
    file_path: str,
    body_lines: Sequence[str],
) -> list[SecretFinding]:
    findings: list[SecretFinding] = []
    current_line = 1
    in_hunk = False
    for line in body_lines:
        if line.startswith("@@ "):
            m = HUNK_HEADER_RE.match(line)
            if m:
                current_line = int(m.group(1))
                in_hunk = True
            continue
        if not in_hunk:
            continue
        if line.startswith("+"):
            findings.extend(
                scan_diff_line_for_secrets(scope, file_path, current_line, line[1:])
            )
            current_line += 1
        elif line.startswith("-"):
            continue
        elif line.startswith(" "):
            current_line += 1
    return findings


def _safe_str(value: object) -> str | None:
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned or None
    return None


def parse_manifest_content(
    filename: str,
    content: str,
    settings_gradle_content: str | None = None,
) -> ManifestInfo | None:
    if filename == "package.json":
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            return ManifestInfo(file=filename, kind="npm", name=None, version=None, extra=(("parse_error", "invalid_json"),))
        if not isinstance(data, dict):
            return None
        return ManifestInfo(
            file=filename,
            kind="npm",
            name=_safe_str(data.get("name")),
            version=_safe_str(data.get("version")),
        )

    if filename == "composer.json":
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            return ManifestInfo(file=filename, kind="php", name=None, version=None, extra=(("parse_error", "invalid_json"),))
        if not isinstance(data, dict):
            return None
        return ManifestInfo(
            file=filename,
            kind="php",
            name=_safe_str(data.get("name")),
            version=_safe_str(data.get("version")),
        )

    if filename == "pyproject.toml":
        import tomllib

        try:
            data = tomllib.loads(content)
        except tomllib.TOMLDecodeError:
            return ManifestInfo(file=filename, kind="python", name=None, version=None, extra=(("parse_error", "invalid_toml"),))
        project = data.get("project") if isinstance(data.get("project"), dict) else {}
        poetry = (
            data.get("tool", {}).get("poetry", {})
            if isinstance(data.get("tool"), dict) and isinstance(data.get("tool", {}).get("poetry"), dict)
            else {}
        )
        name = _safe_str(project.get("name")) or _safe_str(poetry.get("name"))
        version = _safe_str(project.get("version")) or _safe_str(poetry.get("version"))
        return ManifestInfo(file=filename, kind="python", name=name, version=version)

    if filename == "Cargo.toml":
        import tomllib

        try:
            data = tomllib.loads(content)
        except tomllib.TOMLDecodeError:
            return ManifestInfo(file=filename, kind="rust", name=None, version=None, extra=(("parse_error", "invalid_toml"),))
        pkg = data.get("package") if isinstance(data.get("package"), dict) else {}
        ws_pkg = (
            data.get("workspace", {}).get("package", {})
            if isinstance(data.get("workspace"), dict) and isinstance(data.get("workspace", {}).get("package"), dict)
            else {}
        )
        name = _safe_str(pkg.get("name"))
        version = _safe_str(pkg.get("version")) or _safe_str(ws_pkg.get("version"))
        return ManifestInfo(file=filename, kind="rust", name=name, version=version)

    if filename == "go.mod":
        mod_m = GO_MODULE_RE.search(content)
        go_m = GO_VERSION_RE.search(content)
        extra = (("go_version", go_m.group(1)),) if go_m else ()
        return ManifestInfo(
            file=filename,
            kind="go",
            name=mod_m.group(1) if mod_m else None,
            version=None,
            extra=extra,
        )

    if filename == "pom.xml":
        import xml.etree.ElementTree as ET

        upper = content.upper()
        if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
            return ManifestInfo(file=filename, kind="maven", name=None, version=None, extra=(("parse_error", "unsafe_xml_dtd"),))
        try:
            root = ET.fromstring(content)
        except ET.ParseError:
            return ManifestInfo(file=filename, kind="maven", name=None, version=None, extra=(("parse_error", "invalid_xml"),))
        group_id: str | None = None
        artifact_id: str | None = None
        version: str | None = None
        for child in root:
            tag = child.tag.rsplit("}", 1)[-1]
            text = _safe_str(child.text)
            if tag == "groupId" and group_id is None:
                group_id = text
            elif tag == "artifactId" and artifact_id is None:
                artifact_id = text
            elif tag == "version" and version is None:
                version = text
        name = f"{group_id}:{artifact_id}" if group_id and artifact_id else (artifact_id or group_id)
        return ManifestInfo(file=filename, kind="maven", name=name, version=version)

    if filename == "build.gradle.kts":
        ver_m = GRADLE_VERSION_RE.search(content)
        grp_m = GRADLE_GROUP_RE.search(content)
        root_name: str | None = None
        if settings_gradle_content:
            rn_m = GRADLE_ROOT_NAME_RE.search(settings_gradle_content)
            if rn_m:
                root_name = rn_m.group(1)
        group = grp_m.group(1) if grp_m else None
        if group and root_name:
            name = f"{group}:{root_name}"
        else:
            name = root_name or group
        return ManifestInfo(
            file=filename,
            kind="gradle",
            name=name,
            version=ver_m.group(1) if ver_m else None,
        )

    return None


class GitCommitContextService:
    def __init__(self, git_port: GitCommandPort, fs_port: FileSystemPort) -> None:
        self._git = git_port
        self._fs = fs_port

    def collect(
        self,
        repo: str = ".",
        mode: str = "staged",
        files: Sequence[str] | None = None,
        max_diff_lines: int = DEFAULT_MAX_DIFF_LINES,
        scan_untracked: bool = False,
    ) -> CommitContextReport:
        if mode not in VALID_MODES:
            raise GitContextError("INVALID_ARGUMENT", f"Unsupported mode '{mode}'.")
        if max_diff_lines < 0:
            raise GitContextError("INVALID_ARGUMENT", "max_diff_lines must be >= 0.")

        file_filters = validate_file_filters(files)
        resolved_dir = self._fs.resolve_dir(repo)

        top_res = self._git.run_git(resolved_dir, ("rev-parse", "--show-toplevel"))
        if top_res.returncode != 0:
            err_msg = top_res.stderr.decode("utf-8", errors="replace").strip() or "Not a git repository."
            raise GitContextError("NOT_A_GIT_REPO", err_msg)
        repo_root = Path(top_res.stdout.decode("utf-8", errors="replace").strip()).resolve()

        status_res = self._git.run_git(repo_root, ("status", "--porcelain=v1", "-z", "-b"))
        if status_res.returncode != 0:
            raise GitContextError(
                "GIT_STATUS_FAILED",
                status_res.stderr.decode("utf-8", errors="replace").strip() or "git status failed.",
            )
        branch, status = parse_porcelain_status_z(status_res.stdout, file_filters)

        head = self._read_head(repo_root)
        tags_res = self._git.run_git(repo_root, ("tag", "--list", "--sort=-v:refname"))
        recent_tags = parse_semver_tags(tags_res.stdout) if tags_res.returncode == 0 else ()
        manifests = self._audit_manifests(repo_root)

        warnings: list[str] = []
        if head.sha is None:
            warnings.append("Repository has an unborn HEAD (no commits yet).")
        if status.anomalous:
            warnings.append(
                f"Detected {len(status.anomalous)} anomalous status entry(ies) requiring attention."
            )

        resolved_mode, target_scopes = self._resolve_mode(mode, status)

        diffs: list[DiffSection] = []
        secret_findings: list[SecretFinding] = []
        for scope in target_scopes:
            if scope == "staged" and not status.staged and not status.anomalous:
                diffs.append(DiffSection(scope=scope, stat_summary="", files=()))
                continue
            if scope == "unstaged" and not status.unstaged and not status.anomalous:
                diffs.append(DiffSection(scope=scope, stat_summary="", files=()))
                continue
            section, secrets = self._collect_diff_section(
                repo_root=repo_root,
                scope=scope,
                file_filters=file_filters,
                max_diff_lines=max_diff_lines,
            )
            diffs.append(section)
            secret_findings.extend(secrets)

        if scan_untracked and status.untracked:
            secret_findings.extend(
                self._scan_untracked_files(repo_root, status.untracked, file_filters)
            )

        if secret_findings:
            warnings.append(
                f"Detected {len(secret_findings)} potential secret/credential leak(s)."
            )

        return CommitContextReport(
            ok=True,
            repo=str(repo_root),
            requested_mode=mode,
            resolved_mode=resolved_mode,
            branch=branch,
            head=head,
            recent_semver_tags=recent_tags,
            manifests=manifests,
            status=status,
            diffs=tuple(diffs),
            secret_findings=tuple(secret_findings),
            warnings=tuple(warnings),
        )

    def _read_head(self, repo_root: Path) -> HeadInfo:
        res = self._git.run_git(repo_root, ("log", "-n", "1", "--format=%h%x00%s"))
        if res.returncode != 0 or not res.stdout:
            return HeadInfo(sha=None, subject=None)
        raw = res.stdout.rstrip(b"\r\n")
        if b"\x00" not in raw:
            sha = raw.decode("utf-8", errors="replace").strip() or None
            return HeadInfo(sha=sha, subject=None)
        sha_b, subj_b = raw.split(b"\x00", 1)
        return HeadInfo(
            sha=sha_b.decode("utf-8", errors="replace").strip() or None,
            subject=subj_b.decode("utf-8", errors="replace").strip() or None,
        )

    def _audit_manifests(self, repo_root: Path) -> tuple[ManifestInfo, ...]:
        manifests: list[ManifestInfo] = []
        settings_gradle: str | None = None
        for filename in MANIFEST_FILENAMES:
            content = self._fs.read_root_file_if_regular(repo_root, filename)
            if content is None:
                continue
            if filename == "build.gradle.kts" and settings_gradle is None:
                settings_gradle = self._fs.read_root_file_if_regular(repo_root, "settings.gradle.kts")
            parsed = parse_manifest_content(filename, content, settings_gradle)
            if parsed is not None:
                manifests.append(parsed)
        return tuple(manifests)

    def _resolve_mode(self, mode: str, status: RepoStatus) -> tuple[str, tuple[str, ...]]:
        if mode == "staged":
            return "staged", ("staged",)
        if mode == "unstaged":
            return "unstaged", ("unstaged",)
        if status.staged:
            return "staged", ("staged",)
        return "both", ("staged", "unstaged")

    def _scan_untracked_files(
        self,
        repo_root: Path,
        untracked_entries: Sequence[StatusEntry],
        file_filters: Sequence[str],
    ) -> list[SecretFinding]:
        pathspec_args = ("--", *file_filters) if file_filters else ()
        ls_res = self._git.run_git(
            repo_root,
            ("ls-files", "--others", "--exclude-standard", "-z", *pathspec_args),
        )
        candidate_paths: list[str]
        if ls_res.returncode == 0 and ls_res.stdout:
            candidate_paths = [
                tok.decode("utf-8", errors="replace")
                for tok in ls_res.stdout.split(b"\x00")
                if tok
            ]
        else:
            candidate_paths = [
                entry.path for entry in untracked_entries if not entry.path.endswith("/")
            ]

        findings: list[SecretFinding] = []
        for rel_path in candidate_paths:
            if file_filters and not matches_file_filters(rel_path, file_filters):
                continue
            if PurePosixPath(rel_path).name in LOCKFILE_NAMES:
                continue
            raw_bytes = self._fs.read_rel_bytes_if_regular(
                repo_root, rel_path, max_bytes=MAX_MANIFEST_BYTES
            )
            if raw_bytes is None or b"\x00" in raw_bytes:
                continue
            text = raw_bytes.decode("utf-8", errors="replace")
            if not SECRET_PREFILTER_RE.search(text):
                continue
            lines = (text[:-1] if text.endswith("\n") else text).split("\n")
            last_pos = 0
            line_acc = 0
            candidate_indices: set[int] = set()
            for pre_match in SECRET_PREFILTER_RE.finditer(text):
                pos = pre_match.start()
                line_acc += text.count("\n", last_pos, pos)
                last_pos = pos
                candidate_indices.add(line_acc)
            for idx in sorted(candidate_indices):
                findings.extend(
                    scan_diff_line_for_secrets("untracked", rel_path, idx + 1, lines[idx])
                )
        return findings

    def _collect_diff_section(
        self,
        repo_root: Path,
        scope: str,
        file_filters: Sequence[str],
        max_diff_lines: int,
    ) -> tuple[DiffSection, list[SecretFinding]]:
        cached_flag = ("--cached",) if scope == "staged" else ()
        pathspec_args = ("--", *file_filters) if file_filters else ()

        numstat_res = self._git.run_git(
            repo_root,
            ("diff", *cached_flag, "--no-textconv", "--no-ext-diff", "--numstat", "-z", *pathspec_args),
        )
        if numstat_res.returncode != 0:
            raise GitContextError(
                "GIT_DIFF_FAILED",
                numstat_res.stderr.decode("utf-8", errors="replace").strip() or "git diff --numstat failed.",
            )
        numstats = parse_numstat_z(numstat_res.stdout)
        if not numstats:
            return DiffSection(scope=scope, stat_summary="", files=()), []

        stat_res = self._git.run_git(
            repo_root,
            ("diff", *cached_flag, "--no-textconv", "--no-ext-diff", "--stat=120", *pathspec_args),
        )
        stat_lines_map, stat_summary = (
            parse_stat_lines(stat_res.stdout) if stat_res.returncode == 0 else ({}, "")
        )

        scope_file_paths = {item.path for item in numstats}
        stat_only_reasons: dict[str, str] = {}
        diff_scan_paths: list[str] = []
        seen_scan_paths: set[str] = set()

        for entry in numstats:
            basename = PurePosixPath(entry.path).name
            if entry.is_binary:
                stat_only_reasons[entry.path] = "binary"
            elif basename in LOCKFILE_NAMES:
                stat_only_reasons[entry.path] = "lockfile"
            else:
                for candidate_path in (entry.path, entry.orig_path):
                    if candidate_path is not None and candidate_path not in seen_scan_paths:
                        seen_scan_paths.add(candidate_path)
                        diff_scan_paths.append(candidate_path)
                if is_readme_i18n_with_primary(entry.path, scope_file_paths):
                    stat_only_reasons[entry.path] = "readme_i18n_with_primary"

        parsed_sections_by_path: dict[str, tuple[list[str], list[str]]] = {}
        secret_findings: list[SecretFinding] = []
        known_paths = {item.path for item in numstats}

        for idx in range(0, len(diff_scan_paths), DIFF_PATH_CHUNK_SIZE):
            chunk = diff_scan_paths[idx : idx + DIFF_PATH_CHUNK_SIZE]
            diff_res = self._git.run_git(
                repo_root,
                ("diff", *cached_flag, "-U3", "--no-color", "--no-textconv", "--no-ext-diff", "--", *chunk),
            )
            if diff_res.returncode != 0:
                raise GitContextError(
                    "GIT_DIFF_FAILED",
                    diff_res.stderr.decode("utf-8", errors="replace").strip() or "git diff failed.",
                )
            raw_diff = diff_res.stdout.decode("utf-8", errors="replace")
            for fpath, header_lines, body_lines in split_unified_diff_by_file(raw_diff, known_paths):
                sec_findings, redacted_body = scan_and_redact_section(scope, fpath, body_lines)
                secret_findings.extend(sec_findings)
                parsed_sections_by_path[fpath] = (header_lines, redacted_body)

        file_reports: list[FileDiffReport] = []
        for entry in numstats:
            stat_text = stat_lines_map.get(entry.path) or format_numstat_line(entry)
            reason = stat_only_reasons.get(entry.path)
            if reason is not None:
                header_lines, _ = parsed_sections_by_path.get(entry.path, ([], []))
                file_reports.append(
                    FileDiffReport(
                        path=entry.path,
                        stat=stat_text,
                        stat_only=True,
                        stat_only_reason=reason,
                        truncated=False,
                        total_lines=0,
                        shown_lines=0,
                        header="\n".join(header_lines),
                        body="",
                    )
                )
                continue

            header_lines, body_lines = parsed_sections_by_path.get(entry.path, ([], []))
            total_lines = len(body_lines)
            if total_lines > max_diff_lines:
                shown_body = body_lines[:max_diff_lines] if max_diff_lines > 0 else []
                file_reports.append(
                    FileDiffReport(
                        path=entry.path,
                        stat=stat_text,
                        stat_only=False,
                        stat_only_reason=None,
                        truncated=True,
                        total_lines=total_lines,
                        shown_lines=len(shown_body),
                        header="\n".join(header_lines),
                        body="\n".join(shown_body),
                    )
                )
            else:
                file_reports.append(
                    FileDiffReport(
                        path=entry.path,
                        stat=stat_text,
                        stat_only=False,
                        stat_only_reason=None,
                        truncated=False,
                        total_lines=total_lines,
                        shown_lines=total_lines,
                        header="\n".join(header_lines),
                        body="\n".join(body_lines),
                    )
                )

        return (
            DiffSection(scope=scope, stat_summary=stat_summary, files=tuple(file_reports)),
            secret_findings,
        )


def format_report_text(report: CommitContextReport) -> str:
    head_desc = f"{report.head.sha} {report.head.subject or ''}".strip() if report.head.sha else "(unborn HEAD)"
    lines = [
        f"REPO: {report.repo} | BRANCH: {report.branch} | HEAD: {head_desc} | MODE: {report.resolved_mode} (requested={report.requested_mode})",
        f"TAGS (SemVer): {', '.join(report.recent_semver_tags) if report.recent_semver_tags else '(none)'}",
    ]
    if report.manifests:
        manifest_parts = []
        for m in report.manifests:
            ver = m.version or "n/a"
            name = m.name or "n/a"
            extra_str = f" ({', '.join(f'{k}={v}' for k, v in m.extra)})" if m.extra else ""
            manifest_parts.append(f"{m.file}[{m.kind}]: {name}@{ver}{extra_str}")
        lines.append(f"MANIFESTS: {'; '.join(manifest_parts)}")
    else:
        lines.append("MANIFESTS: (none)")

    lines.append(
        "STATUS: "
        f"staged={len(report.status.staged)} "
        f"unstaged={len(report.status.unstaged)} "
        f"untracked={len(report.status.untracked)} "
        f"anomalous={len(report.status.anomalous)}"
    )
    for label, group in (
        ("STAGED", report.status.staged),
        ("UNSTAGED", report.status.unstaged),
        ("UNTRACKED", report.status.untracked),
        ("ANOMALOUS", report.status.anomalous),
    ):
        for entry in group:
            orig = f" <- {entry.orig_path}" if entry.orig_path else ""
            reason = f" ({entry.reason})" if entry.reason else ""
            lines.append(f"  [{label}] {entry.code} {entry.path}{orig}{reason}")

    if report.warnings:
        lines.append("WARNINGS:")
        for w in report.warnings:
            lines.append(f"  - {w}")

    if report.secret_findings:
        lines.append("SECRET_FINDINGS:")
        for f in report.secret_findings:
            lines.append(f"  - [{f.scope}] {f.file}:{f.line} {f.secret_type} ({f.masked_match})")

    for section in report.diffs:
        lines.append(f"DIFF [{section.scope}]:")
        if not section.files:
            lines.append("  (no changes)")
            continue
        if section.stat_summary:
            lines.append(f"  STAT_SUMMARY: {section.stat_summary}")
        for fdiff in section.files:
            if fdiff.stat_only:
                lines.append(f"  [STAT-ONLY:{fdiff.stat_only_reason}] {fdiff.stat}")
                continue
            if fdiff.header:
                lines.append(fdiff.header)
            if fdiff.body:
                lines.append(fdiff.body)
            if fdiff.truncated:
                lines.append(
                    f"... [TRUNCATED: showed {fdiff.shown_lines}/{fdiff.total_lines} diff lines | stat: {fdiff.stat}]"
                )

    return "\n".join(lines)


KNOWN_VALUE_FLAGS = frozenset({"--repo", "--mode", "--max-diff-lines"})
KNOWN_BOOL_FLAGS = frozenset({"--json", "--scan-untracked", "-h", "--help"})
KNOWN_ALL_FLAGS = KNOWN_VALUE_FLAGS | KNOWN_BOOL_FLAGS | {"--files"}
KNOWN_EQ_PREFIXES = ("--repo=", "--mode=", "--max-diff-lines=", "--files=")


def extract_files_from_argv(raw_argv: Sequence[str]) -> tuple[list[str], list[str] | None]:
    cleaned_argv: list[str] = []
    extracted_files: list[str] = []
    has_files_flag = False
    idx = 0
    total = len(raw_argv)
    while idx < total:
        tok = raw_argv[idx]
        if tok in KNOWN_VALUE_FLAGS:
            cleaned_argv.append(tok)
            if idx + 1 < total:
                cleaned_argv.append(raw_argv[idx + 1])
                idx += 2
            else:
                idx += 1
            continue
        if tok.startswith("--files="):
            has_files_flag = True
            extracted_files.append(tok[len("--files=") :])
            idx += 1
            continue
        if tok == "--files":
            j = idx + 1
            collected: list[str] = []
            while j < total:
                nxt = raw_argv[j]
                if nxt in KNOWN_ALL_FLAGS or nxt.startswith(KNOWN_EQ_PREFIXES):
                    break
                collected.append(nxt)
                j += 1
            if not collected:
                cleaned_argv.append(tok)
                idx += 1
                continue
            has_files_flag = True
            extracted_files.extend(collected)
            idx = j
            continue
        cleaned_argv.append(tok)
        idx += 1
    return cleaned_argv, (extracted_files if has_files_flag else None)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="git_commit_context.py",
        description="Read-only Git commit context collector with manifest audit, smart diff filtering, and secret scanning.",
    )
    parser.add_argument("--repo", default=".")
    parser.add_argument("--mode", choices=VALID_MODES, default="staged")
    parser.add_argument("--files", nargs="+", default=None)
    parser.add_argument("--max-diff-lines", type=int, default=DEFAULT_MAX_DIFF_LINES)
    parser.add_argument("--scan-untracked", action="store_true", default=False)
    parser.add_argument("--json", action="store_true", default=False)
    return parser


def emit_error(as_json: bool, code: str, message: str) -> None:
    if as_json:
        payload = {"ok": False, "error": {"code": code, "message": message}}
        sys.stderr.write(json.dumps(payload, ensure_ascii=False) + "\n")
    else:
        sys.stderr.write(f"error [{code}]: {message}\n")


def main(argv: Sequence[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    wants_json = "--json" in raw_argv
    cleaned_argv, extracted_files = extract_files_from_argv(raw_argv)
    parser = build_parser()
    try:
        if wants_json:
            with contextlib.redirect_stderr(io.StringIO()):
                args = parser.parse_args(cleaned_argv)
        else:
            args = parser.parse_args(cleaned_argv)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 2
        if code != 0 and wants_json:
            emit_error(True, "USAGE_ERROR", "Invalid CLI arguments.")
        return code

    target_files = extracted_files if extracted_files is not None else args.files
    service = GitCommitContextService(
        git_port=SubprocessGitAdapter(),
        fs_port=LocalFileSystemAdapter(),
    )
    try:
        report = service.collect(
            repo=args.repo,
            mode=args.mode,
            files=target_files,
            max_diff_lines=args.max_diff_lines,
            scan_untracked=args.scan_untracked,
        )
        if args.json:
            print(json.dumps(report.to_dict(), ensure_ascii=False))
        else:
            print(format_report_text(report))
        return 0
    except GitContextError as exc:
        emit_error(args.json, exc.code, exc.message)
        return 1
    except OSError as exc:
        emit_error(args.json, "IO_ERROR", str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
