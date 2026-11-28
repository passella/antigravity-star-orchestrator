import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import tracemalloc
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SCRIPTS_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = SCRIPTS_ROOT / "python" / "git_commit_context.py"


def load_module():
    spec = importlib.util.spec_from_file_location("git_commit_context_mod", str(SCRIPT_PATH))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["git_commit_context_mod"] = module
    spec.loader.exec_module(module)
    return module


MOD = load_module()


class FakeGitPort:
    def __init__(self, responses: dict[tuple[str, ...], object] | None = None) -> None:
        self._responses = dict(responses or {})
        self.recorded_calls: list[tuple[Path, tuple[str, ...]]] = []

    def run_git(self, repo_root: Path, args):
        key = tuple(args)
        self.recorded_calls.append((repo_root, key))
        if key in self._responses:
            val = self._responses[key]
            if isinstance(val, BaseException):
                raise val
            return val
        for prefix, val in self._responses.items():
            if key[: len(prefix)] == prefix:
                if isinstance(val, BaseException):
                    raise val
                return val
        return MOD.GitCommandResult(returncode=0, stdout=b"", stderr=b"")


class FakeFsPort:
    def __init__(
        self,
        resolved_path: Path | None = None,
        resolve_error: Exception | None = None,
        files: dict[str, str] | None = None,
    ) -> None:
        self._resolved = resolved_path or Path("/tmp/fake-repo")
        self._resolve_error = resolve_error
        self._files = dict(files or {})

    def resolve_dir(self, raw_path: str) -> Path:
        if self._resolve_error is not None:
            raise self._resolve_error
        return self._resolved

    def read_root_file_if_regular(
        self, repo_root: Path, filename: str, max_bytes: int = MOD.MAX_MANIFEST_BYTES
    ) -> str | None:
        return self._files.get(filename)

    def read_rel_bytes_if_regular(
        self, repo_root: Path, rel_path: str, max_bytes: int = MOD.MAX_MANIFEST_BYTES
    ) -> bytes | None:
        val = self._files.get(rel_path)
        if val is None:
            return None
        return val.encode("utf-8")


def init_git_repo(repo_dir: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo_dir, check=True)


def commit_file(repo_dir: Path, rel_path: str, content: str | bytes, msg: str) -> None:
    target = repo_dir / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        target.write_bytes(content)
    else:
        target.write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", "--", rel_path], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-q", "-m", msg], cwd=repo_dir, check=True)


class TestGitCommitContextUnit(unittest.TestCase):
    def test_validation_exceptions_failure_first(self) -> None:
        service = MOD.GitCommitContextService(FakeGitPort(), FakeFsPort())

        with self.assertRaises(MOD.GitContextError) as ctx_mode:
            service.collect(mode="invalid")
        self.assertEqual(ctx_mode.exception.code, "INVALID_ARGUMENT")

        with self.assertRaises(MOD.GitContextError) as ctx_bva:
            service.collect(max_diff_lines=-1)
        self.assertEqual(ctx_bva.exception.code, "INVALID_ARGUMENT")

        for bad_files in ([""], ["  "], ["a\x00b"], ["a\nb"], ["/etc/passwd"], ["~/secret"], ["../escape"], ["."]):
            with self.assertRaises(MOD.GitContextError) as ctx_files:
                service.collect(files=bad_files)
            self.assertEqual(ctx_files.exception.code, "INVALID_ARGUMENT")

    def test_git_port_and_fs_port_error_propagation(self) -> None:
        fs_err = MOD.GitCommitContextService(
            FakeGitPort(),
            FakeFsPort(resolve_error=MOD.GitContextError("REPO_NOT_FOUND", "missing")),
        )
        with self.assertRaises(MOD.GitContextError) as ctx_fs:
            fs_err.collect(repo="/tmp/does-not-exist")
        self.assertEqual(ctx_fs.exception.code, "REPO_NOT_FOUND")

        non_git = MOD.GitCommitContextService(
            FakeGitPort(
                {("rev-parse", "--show-toplevel"): MOD.GitCommandResult(128, b"", b"not a git repo")}
            ),
            FakeFsPort(),
        )
        with self.assertRaises(MOD.GitContextError) as ctx_ng:
            non_git.collect()
        self.assertEqual(ctx_ng.exception.code, "NOT_A_GIT_REPO")

        timeout_svc = MOD.GitCommitContextService(
            FakeGitPort({("rev-parse", "--show-toplevel"): MOD.GitContextError("GIT_TIMEOUT", "timeout")}),
            FakeFsPort(),
        )
        with self.assertRaises(MOD.GitContextError) as ctx_to:
            timeout_svc.collect()
        self.assertEqual(ctx_to.exception.code, "GIT_TIMEOUT")

    def test_parse_porcelain_status_z_and_auto_mode_resolution(self) -> None:
        raw_ad = b"## main\x00AD ghost.py\x00"
        branch, status_ad = MOD.parse_porcelain_status_z(raw_ad)
        self.assertEqual(branch, "main")
        self.assertEqual(len(status_ad.staged), 0)
        self.assertEqual(len(status_ad.anomalous), 1)
        self.assertEqual(status_ad.anomalous[0].code, "AD")
        self.assertEqual(status_ad.anomalous[0].reason, "staged_deleted_in_worktree")

        raw_mixed = (
            b"## feature/x...origin/feature/x [ahead 1]\x00"
            b"M  app.py\x00"
            b"MM both.py\x00"
            b"R  new name.py\x00old name.py\x00"
            b"?? untracked.txt\x00"
            b"UU conflict.py\x00"
        )
        branch2, status2 = MOD.parse_porcelain_status_z(raw_mixed)
        self.assertEqual(branch2, "feature/x")
        self.assertEqual([e.path for e in status2.staged], ["app.py", "both.py", "new name.py"])
        self.assertEqual(status2.staged[2].orig_path, "old name.py")
        self.assertEqual([e.path for e in status2.unstaged], ["both.py"])
        self.assertEqual([e.path for e in status2.untracked], ["untracked.txt"])
        self.assertEqual(status2.anomalous[0].reason, "unmerged_conflict")

        svc = MOD.GitCommitContextService(FakeGitPort(), FakeFsPort())
        self.assertEqual(svc._resolve_mode("auto", status_ad), ("both", ("staged", "unstaged")))
        self.assertEqual(svc._resolve_mode("auto", status2), ("staged", ("staged",)))
        empty_status = MOD.RepoStatus((), (), (), ())
        self.assertEqual(svc._resolve_mode("auto", empty_status), ("both", ("staged", "unstaged")))

    def test_manifest_parsing_and_xxe_guard(self) -> None:
        self.assertEqual(
            MOD.parse_manifest_content("package.json", '{"name": "web", "version": "1.2.3"}').version,
            "1.2.3",
        )
        self.assertEqual(
            MOD.parse_manifest_content(
                "pyproject.toml", '[project]\nname = "cli"\nversion = "0.4.0"\n'
            ).version,
            "0.4.0",
        )
        self.assertEqual(
            MOD.parse_manifest_content(
                "Cargo.toml", '[package]\nname = "core"\nversion = "2.0.1"\n'
            ).version,
            "2.0.1",
        )
        go_info = MOD.parse_manifest_content("go.mod", "module github.com/acme/svc\n\ngo 1.23.0\n")
        self.assertEqual(go_info.name, "github.com/acme/svc")
        self.assertEqual(dict(go_info.extra)["go_version"], "1.23.0")

        pom_bad = MOD.parse_manifest_content(
            "pom.xml", '<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><project/>'
        )
        self.assertEqual(dict(pom_bad.extra)["parse_error"], "unsafe_xml_dtd")

        pom_ok = MOD.parse_manifest_content(
            "pom.xml",
            '<project xmlns="http://maven.apache.org/POM/4.0.0"><groupId>com.acme</groupId><artifactId>app</artifactId><version>3.1.0</version></project>',
        )
        self.assertEqual(pom_ok.name, "com.acme:app")
        self.assertEqual(pom_ok.version, "3.1.0")

        gradle = MOD.parse_manifest_content(
            "build.gradle.kts",
            'group = "com.acme"\nversion = "1.5.0"\n',
            settings_gradle_content='rootProject.name = "android-app"\n',
        )
        self.assertEqual(gradle.name, "com.acme:android-app")
        self.assertEqual(gradle.version, "1.5.0")

        composer = MOD.parse_manifest_content("composer.json", '{"name": "acme/php", "version": "4.0.0"}')
        self.assertEqual(composer.version, "4.0.0")

    def test_masking_and_max_diff_lines_boundary_values(self) -> None:
        self.assertEqual(MOD.mask_secret_value("short10chr"), "***")
        self.assertEqual(MOD.mask_secret_value("elevenchars"), "elev***rs")
        self.assertEqual(MOD.mask_secret_value("-----BEGIN RSA PRIVATE KEY-----"), "-----BEGIN *** PRIVATE KEY-----")

        raw_diff = (
            "diff --git a/big.txt b/big.txt\n"
            "index 1111111..2222222 100644\n"
            "--- a/big.txt\n"
            "+++ b/big.txt\n"
            "@@ -1,3 +1,5 @@\n"
            "+line1\n"
            "+line2\n"
            "+line3\n"
            "+line4\n"
        )
        parsed = MOD.split_unified_diff_by_file(raw_diff, {"big.txt"})
        self.assertEqual(len(parsed), 1)
        fpath, _, body = parsed[0]
        self.assertEqual(fpath, "big.txt")
        self.assertEqual(len(body), 5)

        fake_git = FakeGitPort(
            {
                ("rev-parse", "--show-toplevel"): MOD.GitCommandResult(0, b"/tmp/fake-repo\n", b""),
                ("status", "--porcelain=v1", "-z", "-b"): MOD.GitCommandResult(0, b"## main\x00M  big.txt\x00", b""),
                ("log", "-n", "1", "--format=%h%x00%s"): MOD.GitCommandResult(0, b"abc1234\x00init\n", b""),
                ("tag", "--list", "--sort=-v:refname"): MOD.GitCommandResult(0, b"v1.0.0\n", b""),
                ("diff", "--cached", "--no-textconv", "--no-ext-diff", "--numstat", "-z"): MOD.GitCommandResult(
                    0, b"4\t0\tbig.txt\x00", b""
                ),
                ("diff", "--cached", "--no-textconv", "--no-ext-diff", "--stat=120"): MOD.GitCommandResult(
                    0, b" big.txt | 4 ++++\n 1 file changed\n", b""
                ),
                (
                    "diff",
                    "--cached",
                    "-U3",
                    "--no-color",
                    "--no-textconv",
                    "--no-ext-diff",
                    "--",
                    "big.txt",
                ): MOD.GitCommandResult(0, raw_diff.encode("utf-8"), b""),
            }
        )
        svc = MOD.GitCommitContextService(fake_git, FakeFsPort())

        rep_below = svc.collect(mode="staged", max_diff_lines=4)
        self.assertTrue(rep_below.diffs[0].files[0].truncated)
        self.assertEqual(rep_below.diffs[0].files[0].shown_lines, 4)

        rep_exact = svc.collect(mode="staged", max_diff_lines=5)
        self.assertFalse(rep_exact.diffs[0].files[0].truncated)
        self.assertEqual(rep_exact.diffs[0].files[0].shown_lines, 5)

        rep_above = svc.collect(mode="staged", max_diff_lines=6)
        self.assertFalse(rep_above.diffs[0].files[0].truncated)

        rep_zero = svc.collect(mode="staged", max_diff_lines=0)
        self.assertTrue(rep_zero.diffs[0].files[0].truncated)
        self.assertEqual(rep_zero.diffs[0].files[0].shown_lines, 0)
        self.assertIn("diff --git", rep_zero.diffs[0].files[0].header)

    def test_unquote_git_c_path_and_cr_splitter_resistance(self) -> None:
        self.assertEqual(
            MOD.unquote_git_c_path('"weird \\"quote\\"\\\\tab\\t\\303\\251.txt"'),
            'weird "quote"\\tab\té.txt',
        )
        self.assertEqual(MOD.unquote_git_c_path("plain.txt"), "plain.txt")

        raw_cr_diff = (
            "diff --git a/a.txt b/a.txt\n"
            "index 1111111..2222222 100644\n"
            "--- a/a.txt\n"
            "+++ b/a.txt\n"
            "@@ -1 +1,2 @@\n"
            "-init\n"
            "+ok\rdiff --git a/x b/x\u2028fake\n"
            "+AWS_KEY = \"AKIA" + "IOSFODNN7EXAMPLE\"\n"
        )
        sections = MOD.split_unified_diff_by_file(raw_cr_diff, {"a.txt"})
        self.assertEqual(len(sections), 1)
        fpath, _, body = sections[0]
        self.assertEqual(fpath, "a.txt")
        findings = MOD.scan_section_secrets("staged", fpath, body)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].secret_type, "aws_access_key")
        self.assertEqual(findings[0].line, 2)
        redacted = "\n".join(MOD.redact_hunk_lines(body))
        self.assertNotIn("AKIA" + "IOSFODNN7EXAMPLE", redacted)
        self.assertIn("AKIA***LE", redacted)


class TestGitCommitContextIntegration(unittest.TestCase):
    def test_staged_normal_manifests_semver_tags_and_json_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_git_repo(repo)
            (repo / "pyproject.toml").write_text('[project]\nname = "demo-tool"\nversion = "0.2.0"\n', encoding="utf-8")
            (repo / "src").mkdir()
            commit_file(repo, "src/main.py", "print('v1')\n", "chore: initial commit")
            for tag in ("v0.1.0", "v0.2.0", "non-semver-tag", "v1.0.0", "v1.1.0", "v1.2.0-rc.1", "v0.0.1"):
                subprocess.run(["git", "tag", tag], cwd=repo, check=True)

            (repo / "src/main.py").write_text("print('v2')\n", encoding="utf-8")
            subprocess.run(["git", "add", "--", "src/main.py"], cwd=repo, check=True)

            proc = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), "--repo", str(repo), "--mode", "staged", "--json"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertTrue(data["ok"])
            self.assertEqual(data["resolved_mode"], "staged")
            self.assertEqual(len(data["recent_semver_tags"]), 5)
            self.assertNotIn("non-semver-tag", data["recent_semver_tags"])
            self.assertEqual(data["manifests"][0]["name"], "demo-tool")
            self.assertEqual(data["manifests"][0]["version"], "0.2.0")
            self.assertEqual(data["status"]["staged"][0]["path"], "src/main.py")
            self.assertIn("print('v2')", data["diffs"][0]["files"][0]["body"])

    def test_anomaly_ad_in_auto_mode_reports_both_clearly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_git_repo(repo)
            commit_file(repo, "base.txt", "base\n", "init")

            ghost = repo / "ghost.py"
            ghost.write_text("x = 1\n", encoding="utf-8")
            subprocess.run(["git", "add", "--", "ghost.py"], cwd=repo, check=True)
            ghost.unlink()

            out_buf = io.StringIO()
            err_buf = io.StringIO()
            with redirect_stdout(out_buf), redirect_stderr(err_buf):
                code = MOD.main(["--repo", str(repo), "--mode", "auto", "--json"])
            self.assertEqual(code, 0, err_buf.getvalue())
            data = json.loads(out_buf.getvalue())
            self.assertEqual(data["resolved_mode"], "both")
            self.assertEqual(data["status"]["staged"], [])
            self.assertEqual(data["status"]["anomalous"][0]["code"], "AD")
            self.assertEqual(data["status"]["anomalous"][0]["path"], "ghost.py")
            self.assertEqual([d["scope"] for d in data["diffs"]], ["staged", "unstaged"])
            self.assertTrue(any("anomalous" in w.lower() for w in data["warnings"]))

    def test_readme_i18n_and_lockfile_and_binary_filters_and_scope_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_git_repo(repo)
            commit_file(repo, "README.md", "# Title\n", "init")
            commit_file(repo, "README.en.md", "# Title EN\n", "en")
            commit_file(repo, "README.es.md", "# Titulo\n", "es")
            commit_file(repo, "README.zh-CN.md", "# BiaoTi\n", "zh")
            commit_file(repo, "package-lock.json", "{}\n", "lock")

            (repo / "README.md").write_text("# Title v2\nPRIMARY_DIFF_MARKER\n", encoding="utf-8")
            (repo / "README.en.md").write_text("# Title EN v2\nEN_SECRET_DIFF_SHOULD_OMIT\n", encoding="utf-8")
            (repo / "README.es.md").write_text("# Titulo v2\nES_OMIT\n", encoding="utf-8")
            (repo / "README.zh-CN.md").write_text("# BiaoTi v2\nZH_OMIT\n", encoding="utf-8")
            (repo / "package-lock.json").write_text('{"lockfileVersion": 3}\n', encoding="utf-8")
            (repo / "icon.bin").write_bytes(b"\x00\x01\x02\xff\xfe\xfd")
            subprocess.run(
                [
                    "git",
                    "add",
                    "--",
                    "README.md",
                    "README.en.md",
                    "README.es.md",
                    "README.zh-CN.md",
                    "package-lock.json",
                    "icon.bin",
                ],
                cwd=repo,
                check=True,
            )

            proc = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), "--repo", str(repo), "--mode", "staged", "--json"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            files_map = {f["path"]: f for f in data["diffs"][0]["files"]}
            self.assertFalse(files_map["README.md"]["stat_only"])
            self.assertIn("PRIMARY_DIFF_MARKER", files_map["README.md"]["body"])
            for i18n_name in ("README.en.md", "README.es.md", "README.zh-CN.md"):
                self.assertTrue(files_map[i18n_name]["stat_only"])
                self.assertEqual(files_map[i18n_name]["stat_only_reason"], "readme_i18n_with_primary")
                self.assertEqual(files_map[i18n_name]["body"], "")
            self.assertTrue(files_map["package-lock.json"]["stat_only"])
            self.assertEqual(files_map["package-lock.json"]["stat_only_reason"], "lockfile")
            self.assertTrue(files_map["icon.bin"]["stat_only"])
            self.assertEqual(files_map["icon.bin"]["stat_only_reason"], "binary")

            proc_only_en = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    "--repo",
                    str(repo),
                    "--mode",
                    "staged",
                    "--files",
                    "README.en.md",
                    "--json",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_only_en.returncode, 0, proc_only_en.stderr)
            en_only_data = json.loads(proc_only_en.stdout)
            en_entry = en_only_data["diffs"][0]["files"][0]
            self.assertFalse(en_entry["stat_only"])
            self.assertIn("EN_SECRET_DIFF_SHOULD_OMIT", en_entry["body"])

        with tempfile.TemporaryDirectory() as tmp2:
            repo2 = Path(tmp2)
            init_git_repo(repo2)
            commit_file(repo2, "init.txt", "ok\n", "init")
            (repo2 / "sub").mkdir()
            (repo2 / "sub/README.md").write_text("# Untracked Primary\n", encoding="utf-8")
            (repo2 / "sub/README.pt.md").write_text("# Traducao Staged\nPT_VISIBLE\n", encoding="utf-8")
            subprocess.run(["git", "add", "--", "sub/README.pt.md"], cwd=repo2, check=True)

            proc2 = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), "--repo", str(repo2), "--mode", "staged", "--json"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            data2 = json.loads(proc2.stdout)
            pt_entry = data2["diffs"][0]["files"][0]
            self.assertEqual(pt_entry["path"], "sub/README.pt.md")
            self.assertFalse(pt_entry["stat_only"])
            self.assertIn("PT_VISIBLE", pt_entry["body"])

    def test_secret_redaction_without_truncation_and_beyond_truncation_json_and_text(self) -> None:
        aws_secret = "AKIA" + "IOSFODNN7EXAMPLE"
        gh_secret = "ghp_" + "AbCdEf1234567890AbCdEf1234567890abcd"
        jwt_secret = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
        bearer_secret = "tok_" + "BearerSecretValue9876543210"
        pw_secret = "S3cur3P@ssw0rd!99"
        pk_header = "-----BEGIN RSA " + "PRIVATE KEY-----"
        openai_secret = "sk-proj-" + "1234567890abcdef1234567890"
        google_secret = "AIza" + "SyDaGmW3y7d8F9q0R1s2T3u4V5w6X7y8Z9a"

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_git_repo(repo)
            commit_file(repo, "config.py", "ok = True\n", "init")

            content_no_pad = (
                f'KEY_PEM = "{pk_header}"\n'
                f'AWS_KEY = "{aws_secret}"\n'
                f'GH_TOKEN = "{gh_secret}"\n'
                f'JWT = "{jwt_secret}"\n'
                f'AUTH = "Bearer {bearer_secret}"\n'
                f'password = "{pw_secret}"\n'
                f'OPENAI = "{openai_secret}"\n'
                f'GKEY = "{google_secret}"\n'
            )
            (repo / "config.py").write_text(content_no_pad, encoding="utf-8")
            subprocess.run(["git", "add", "--", "config.py"], cwd=repo, check=True)

            for extra_flag in (["--json"], []):
                proc = subprocess.run(
                    [sys.executable, str(SCRIPT_PATH), "--repo", str(repo), "--mode", "staged", *extra_flag],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                for raw_secret in (
                    aws_secret,
                    gh_secret,
                    jwt_secret,
                    bearer_secret,
                    pw_secret,
                    pk_header,
                    openai_secret,
                    google_secret,
                ):
                    self.assertNotIn(raw_secret, proc.stdout)
                if extra_flag:
                    data = json.loads(proc.stdout)
                    self.assertFalse(data["diffs"][0]["files"][0]["truncated"])
                    self.assertIn("***", data["diffs"][0]["files"][0]["body"])
                    found_types = {item["type"] for item in data["secret_findings"]}
                    self.assertEqual(
                        found_types,
                        {
                            "private_key",
                            "aws_access_key",
                            "github_token",
                            "jwt_token",
                            "bearer_token",
                            "hardcoded_password",
                            "openai_key",
                            "google_api_key",
                        },
                    )

            padding = "\n".join(f"line_{i} = {i}" for i in range(1, 25))
            (repo / "config.py").write_text(f"{padding}\n{content_no_pad}", encoding="utf-8")
            subprocess.run(["git", "add", "--", "config.py"], cwd=repo, check=True)
            proc_trunc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    "--repo",
                    str(repo),
                    "--mode",
                    "staged",
                    "--max-diff-lines",
                    "5",
                    "--json",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_trunc.returncode, 0, proc_trunc.stderr)
            trunc_data = json.loads(proc_trunc.stdout)
            self.assertTrue(trunc_data["diffs"][0]["files"][0]["truncated"])
            self.assertGreaterEqual(len(trunc_data["secret_findings"]), 8)
            for raw_secret in (aws_secret, gh_secret, jwt_secret, bearer_secret, pw_secret, pk_header):
                self.assertNotIn(raw_secret, proc_trunc.stdout)

    def test_cr_bypass_in_git_diff_detected_and_redacted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_git_repo(repo)
            commit_file(repo, "a.txt", "init\n", "init")
            aws_secret = "AKIA" + "IOSFODNN7EXAMPLE"
            (repo / "a.txt").write_bytes(
                b"ok\rdiff --git a/x b/x\nAWS=\"" + aws_secret.encode("ascii") + b"\"\n"
            )
            subprocess.run(["git", "add", "--", "a.txt"], cwd=repo, check=True)

            proc = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), "--repo", str(repo), "--mode", "staged", "--json"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertNotIn(aws_secret, proc.stdout)
            data = json.loads(proc.stdout)
            self.assertEqual(len(data["secret_findings"]), 1)
            self.assertEqual(data["secret_findings"][0]["type"], "aws_access_key")
            self.assertIn("AKIA***LE", data["diffs"][0]["files"][0]["body"])

    def test_rename_preserves_compact_diff_and_c_quoted_paths_match(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_git_repo(repo)
            original_lines = "\n".join(f"line_{i} = {i}" for i in range(1, 21)) + "\n"
            commit_file(repo, "old_mod.py", original_lines, "init")
            subprocess.run(["git", "mv", "old_mod.py", "new_mod.py"], cwd=repo, check=True)
            (repo / "new_mod.py").write_text(original_lines + "line_21 = 21\n", encoding="utf-8")
            subprocess.run(["git", "add", "--", "new_mod.py"], cwd=repo, check=True)

            weird_quote = 'weird "quote".txt'
            aws_secret = "AKIA" + "IOSFODNN7EXAMPLE"
            (repo / weird_quote).write_text(f'AWS="{aws_secret}"\n', encoding="utf-8")
            subprocess.run(["git", "add", "--", weird_quote], cwd=repo, check=True)

            proc = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), "--repo", str(repo), "--mode", "staged", "--json"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertNotIn(aws_secret, proc.stdout)
            data = json.loads(proc.stdout)
            files_map = {f["path"]: f for f in data["diffs"][0]["files"]}

            rename_entry = files_map["new_mod.py"]
            self.assertLess(rename_entry["total_lines"], 15)
            self.assertIn("rename from old_mod.py", rename_entry["header"])
            self.assertIn("rename to new_mod.py", rename_entry["header"])

            quote_entry = files_map[weird_quote]
            self.assertGreater(quote_entry["total_lines"], 0)
            self.assertIn("AKIA***LE", quote_entry["body"])
            self.assertEqual(data["secret_findings"][0]["file"], weird_quote)

    def test_anti_flag_injection_literal_pathspecs_textconv_fsmonitor_and_symlink_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_git_repo(repo)
            commit_file(repo, "normal.txt", "ok\n", "init")

            tc_marker = repo / "pwn_textconv"
            fsm_marker = repo / "pwn_fsmonitor"
            fsm_script = repo / "fsm.sh"
            fsm_script.write_text(f"#!/bin/sh\ntouch {fsm_marker}\n", encoding="utf-8")
            os.chmod(fsm_script, 0o755)

            subprocess.run(["git", "config", "diff.evil.textconv", f"touch {tc_marker} && cat"], cwd=repo, check=True)
            (repo / ".gitattributes").write_text("*.txt diff=evil\n", encoding="utf-8")
            subprocess.run(["git", "add", "--", ".gitattributes"], cwd=repo, check=True)

            outside_pkg = Path(tmp) / "outside_pkg.json"
            outside_pkg.write_text('{"name": "pwn", "version": "9.9.9"}', encoding="utf-8")
            os.symlink(outside_pkg, repo / "package.json")

            weird_name = "--output=pwned_marker.txt"
            dash_name = "-evil-file.txt"
            magic_name = ":(exclude)b.txt"
            (repo / weird_name).write_text("safe content\n", encoding="utf-8")
            (repo / dash_name).write_text("dash content\n", encoding="utf-8")
            (repo / "normal.txt").write_text("changed\n", encoding="utf-8")
            subprocess.run(["git", "add", "--", weird_name, dash_name, "normal.txt"], cwd=repo, check=True)
            subprocess.run(["git", "config", "core.fsmonitor", str(fsm_script)], cwd=repo, check=True)

            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    "--repo",
                    str(repo),
                    "--mode",
                    "staged",
                    f"--files={weird_name}",
                    "--json",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertFalse((repo / "pwned_marker.txt").exists())
            self.assertFalse(tc_marker.exists())
            self.assertFalse(fsm_marker.exists())
            data = json.loads(proc.stdout)
            self.assertEqual(data["manifests"], [])
            self.assertEqual(data["status"]["staged"][0]["path"], weird_name)
            self.assertEqual(data["diffs"][0]["files"][0]["path"], weird_name)

            proc_magic = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    "--repo",
                    str(repo),
                    "--mode",
                    "staged",
                    f"--files={magic_name}",
                    "--json",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_magic.returncode, 0, proc_magic.stderr)
            magic_data = json.loads(proc_magic.stdout)
            self.assertEqual(magic_data["diffs"][0]["files"], [])

            err_proc = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), "--repo", str(repo / "missing"), "--json"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(err_proc.returncode, 1)
            self.assertEqual(err_proc.stdout, "")
            err_json = json.loads(err_proc.stderr)
            self.assertFalse(err_json["ok"])
            self.assertEqual(err_json["error"]["code"], "REPO_NOT_FOUND")

    def test_latency_under_200ms_and_controlled_inprocess_memory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_git_repo(repo)
            commit_file(repo, "app.py", "a = 1\n", "init")
            (repo / "app.py").write_text("a = 2\nb = 3\n", encoding="utf-8")
            subprocess.run(["git", "add", "--", "app.py"], cwd=repo, check=True)

            t0 = time.perf_counter_ns()
            proc = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), "--repo", str(repo), "--mode", "auto"],
                capture_output=True,
                text=True,
                check=False,
            )
            elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("BRANCH:", proc.stdout)
            self.assertLess(elapsed_ms, 200.0)

            out_buf = io.StringIO()
            err_buf = io.StringIO()
            tracemalloc.start()
            with redirect_stdout(out_buf), redirect_stderr(err_buf):
                code = MOD.main(["--repo", str(repo), "--mode", "auto", "--json"])
            _, peak_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            self.assertEqual(code, 0, err_buf.getvalue())
            self.assertLess(peak_bytes, 16 * 1024 * 1024)

    def test_fifo_nonblock_and_scan_untracked_and_files_dash_without_equals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            init_git_repo(repo)
            commit_file(repo, "base.txt", "ok\n", "init")

            if hasattr(os, "mkfifo"):
                os.mkfifo(repo / "package.json")
                os.mkfifo(repo / "pipe_untracked.txt")

            outside_secret = Path(tmp) / "outside_secret.txt"
            aws_outside = "AKIA" + "IOSFODNN7OUTSIDE"
            outside_secret.write_text(f'AWS="{aws_outside}"\n', encoding="utf-8")
            os.symlink(outside_secret, repo / "sym_secret.txt")

            aws_untracked = "AKIA" + "IOSFODNN7EXAMPLE"
            pw_untracked = "UntrackedP@ss123!"
            (repo / "sub").mkdir()
            (repo / "sub/leak.env").write_text(
                f'AWS_KEY="{aws_untracked}"\npassword="{pw_untracked}"\n',
                encoding="utf-8",
            )
            (repo / "bin_untracked.dat").write_bytes(b"\x00\x01" + aws_untracked.encode("ascii"))
            (repo / "huge_untracked.txt").write_text(
                ("x" * (MOD.MAX_MANIFEST_BYTES + 128)) + f'\nAWS="{aws_untracked}"\n',
                encoding="utf-8",
            )

            proc_default = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), "--repo", str(repo), "--mode", "auto", "--json"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            self.assertEqual(proc_default.returncode, 0, proc_default.stderr)
            default_data = json.loads(proc_default.stdout)
            self.assertEqual(default_data["manifests"], [])
            self.assertEqual(default_data["secret_findings"], [])

            proc_scan = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    "--repo",
                    str(repo),
                    "--mode",
                    "auto",
                    "--scan-untracked",
                    "--json",
                ],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            self.assertEqual(proc_scan.returncode, 0, proc_scan.stderr)
            self.assertNotIn(aws_untracked, proc_scan.stdout)
            self.assertNotIn(pw_untracked, proc_scan.stdout)
            self.assertNotIn(aws_outside, proc_scan.stdout)
            scan_data = json.loads(proc_scan.stdout)
            self.assertEqual(len(scan_data["secret_findings"]), 2)
            self.assertTrue(all(item["scope"] == "untracked" for item in scan_data["secret_findings"]))
            self.assertTrue(all(item["file"] == "sub/leak.env" for item in scan_data["secret_findings"]))
            self.assertEqual(
                {item["type"] for item in scan_data["secret_findings"]},
                {"aws_access_key", "hardcoded_password"},
            )

            dash_file = "-dash-target.txt"
            other_file = "other.txt"
            (repo / dash_file).write_text("dash staged\n", encoding="utf-8")
            (repo / other_file).write_text("other staged\n", encoding="utf-8")
            subprocess.run(["git", "add", "--", dash_file, other_file], cwd=repo, check=True)

            proc_dash = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    "--repo",
                    str(repo),
                    "--mode",
                    "staged",
                    "--files",
                    dash_file,
                    "--scan-untracked",
                    "--json",
                ],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            self.assertEqual(proc_dash.returncode, 0, proc_dash.stderr)
            dash_data = json.loads(proc_dash.stdout)
            self.assertEqual([f["path"] for f in dash_data["diffs"][0]["files"]], [dash_file])
            self.assertEqual(dash_data["secret_findings"], [])

            proc_bad_files = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), "--files", "--json"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_bad_files.returncode, 2)
            bad_err = json.loads(proc_bad_files.stderr)
            self.assertFalse(bad_err["ok"])
            self.assertEqual(bad_err["error"]["code"], "USAGE_ERROR")


if __name__ == "__main__":
    unittest.main()
