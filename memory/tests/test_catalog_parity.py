#!/usr/bin/env python3
from collections.abc import Mapping
import os
from pathlib import Path
import re
import shutil
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
README_ENV_VAR = "GEMINI_README_PATH"
STANDARD_EXTENDS_PREFIX = "> **HERANÇA OBRIGATÓRIA (`EXTENDS`):** [agent-dev-base](~/.gemini/agents/agent-dev-base/AGENT.md)"

PUBLIC_DOC_FILES = (
    "README.md",
    "README.en.md",
    "README.es.md",
    "README.zh-CN.md",
)

CORE_BASE_FILES = (
    "GEMINI.md",
    "agents/COMMON_INSTRUCTIONS.md",
    "agents/orchestrator/AGENT.md",
    "agents/MODEL_ROUTING.md",
    "memory/CORE.template.md",
)

BASELINE_SPECIALIST_DOMAINS = frozenset({
    "default",
    "git",
    "ts-mcp",
    "android-re",
    "android-dev",
    "python",
    "linux-desktop",
    "web",
    "oreilly-dl",
    "rust",
    "epub-translator",
    "kotlin",
    "qa",
    "appsec",
    "go",
    "docker-sandbox",
    "react-ts",
    "llm-agents",
    "ci-cd",
    "linux-gaming",
    "fromsoft-modding",
    "blender",
})

BASELINE_PROJECT_SLUGS = frozenset({
    "github-scrap",
    "install-in-arch",
    "strix",
    "install-appimage",
})

DIRECTORY_TSV_HEADER = "domain\tkind\tpath\textends\tl2_topics\tsummary"
DIRECTORY_TSV_KINDS = frozenset({"global", "specialist", "project"})


def resolve_readme_path(
    repo_root: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> tuple[Path, bool]:
    source_env = os.environ if env is None else env
    raw_override = source_env.get(README_ENV_VAR, "").strip()
    if raw_override:
        return Path(raw_override).expanduser(), True
    base_root = REPO_ROOT if repo_root is None else repo_root
    return base_root / "README.md", False


def discover_agents(agents_dir: str | Path) -> list[tuple[str, str]]:
    agents_path = Path(agents_dir)
    if not agents_path.is_dir():
        return []
    discovered: list[tuple[str, str]] = []
    for entry in sorted(os.listdir(agents_path)):
        if not entry.startswith("agent-") or entry in ("agent-dev-base", "orchestrator"):
            continue
        agent_md = agents_path / entry / "AGENT.md"
        if agent_md.is_file():
            discovered.append((entry, str(agent_md)))
    return discovered


def read_text(path: str | Path) -> str:
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def declares_extends_dev_base(agent_content: str) -> bool:
    return bool(re.search(r"(?m)^>.*EXTENDS.*agent-dev-base", agent_content))


def has_standard_extends_header(agent_content: str) -> bool:
    return any(line.strip().startswith(STANDARD_EXTENDS_PREFIX) for line in agent_content.splitlines()[:10])


def extract_dev_base_scope_agents(dev_base_content: str) -> set[str]:
    header_block = dev_base_content.split("\n---", 1)[0]
    scope_lines = [line for line in header_block.splitlines() if line.strip().startswith("> **Escopo:**")]
    target_text = "\n".join(scope_lines) if scope_lines else header_block
    return {name for name in re.findall(r"`(agent-[a-z0-9-]+)`", target_text) if name != "agent-dev-base"}


def is_agent_registered_in_core(core_content: str, agent_name: str) -> bool:
    clean_name = agent_name.removeprefix("agent-")
    return (
        f"agents/{agent_name}/AGENT.md" in core_content
        or f"**`{clean_name}`**" in core_content
        or f"**`{agent_name}`**" in core_content
    )


def parse_directory_tsv(tsv_content: str) -> tuple[list[list[str]], list[str]]:
    lines = tsv_content.splitlines()
    if not lines or lines[0] != DIRECTORY_TSV_HEADER:
        return [], ["invalid header"]
    rows: list[list[str]] = []
    errors: list[str] = []
    for lineno, line in enumerate(lines[1:], start=2):
        if not line.strip():
            continue
        cells = line.split("\t")
        if len(cells) != 6:
            errors.append(f"line {lineno}: {len(cells)} columns")
            continue
        if cells[1] not in DIRECTORY_TSV_KINDS:
            errors.append(f"line {lineno}: invalid kind {cells[1]!r}")
        elif cells[1] == "specialist" and not Path(cells[2]).expanduser().is_file():
            errors.append(f"line {lineno}: specialist path not found {cells[2]!r}")
        rows.append(cells)
    return rows, errors


def is_agent_registered_in_directory(rows: list[list[str]], agent_name: str) -> bool:
    clean_name = agent_name.removeprefix("agent-")
    for cells in rows:
        if cells[0] in (clean_name, agent_name):
            return True
        if cells[2] not in ("", "-") and Path(cells[2]).expanduser().parent.name == agent_name:
            return True
    return False


def collect_forbidden_identifiers(
    directory_tsv_path: Path | None = None,
    agents_dir: Path | None = None,
) -> tuple[set[str], set[str]]:
    specialist_domains = set(BASELINE_SPECIALIST_DOMAINS)
    project_slugs = set(BASELINE_PROJECT_SLUGS)
    if directory_tsv_path is not None and directory_tsv_path.is_file():
        rows, _ = parse_directory_tsv(read_text(directory_tsv_path))
        for cells in rows:
            domain, kind = cells[0], cells[1]
            if kind == "specialist":
                specialist_domains.add(domain)
                if cells[2] not in ("", "-"):
                    parent_name = Path(cells[2]).expanduser().parent.name
                    if parent_name.startswith("agent-"):
                        specialist_domains.add(parent_name.removeprefix("agent-"))
            elif kind == "project":
                project_slugs.add(domain.removeprefix("proj:"))
    if agents_dir is not None and agents_dir.is_dir():
        for name, _ in discover_agents(agents_dir):
            specialist_domains.add(name.removeprefix("agent-"))
    return specialist_domains, project_slugs


def find_specialist_leaks_in_text(
    text: str,
    specialist_domains: set[str] | frozenset[str],
    project_slugs: set[str] | frozenset[str],
    *,
    allow_mem_runtime_refs: bool = False,
) -> list[tuple[int, str, str]]:
    leaks: list[tuple[int, str, str]] = []
    hyphenated_domains = sorted(d for d in specialist_domains if "-" in d)
    all_domains = sorted(specialist_domains)
    sorted_projects = sorted(project_slugs)

    agent_path_re = re.compile(r"agents/agent-")
    agent_id_re = re.compile(r"\bagent-(?!id\b|memory-architecture\b)[a-z0-9][a-z0-9-]*\b")
    proj_prefix_re = re.compile(r"\bproj:(?!<)[a-zA-Z0-9._-]+")
    fixed_catalog_re = re.compile(
        r"(?:\b\d+\s+(?:agentes?\s+especialistas|specialist\s+agents|个专家智能体)|Cat[aá]logo\s+Completo\s+(?:dos|de\s+los)\s+\d+\s+Agentes|Complete\s+Catalog\s+of\s+the\s+\d+\s+Specialist)",
        re.IGNORECASE,
    )
    quoted_domain_re = (
        re.compile(r"(?:`|\")(" + "|".join(re.escape(d) for d in all_domains) + r")(?:`|\")")
        if all_domains
        else None
    )
    hyphenated_domain_re = (
        re.compile(r"\b(" + "|".join(re.escape(d) for d in hyphenated_domains) + r")\b")
        if hyphenated_domains
        else None
    )
    project_slug_re = (
        re.compile(r"\b(" + "|".join(re.escape(p) for p in sorted_projects) + r")\b")
        if sorted_projects
        else None
    )

    for lineno, line in enumerate(text.splitlines(), start=1):
        if agent_path_re.search(line):
            leaks.append((lineno, "agents/agent-", line.strip()))
        for m in agent_id_re.finditer(line):
            token = m.group(0)
            if allow_mem_runtime_refs and token == "agent-dev-base" and (
                "EXTENDS" in line or 'item == "agent-"' in line
            ):
                continue
            leaks.append((lineno, token, line.strip()))
        for m in proj_prefix_re.finditer(line):
            leaks.append((lineno, m.group(0), line.strip()))
        if project_slug_re:
            for m in project_slug_re.finditer(line):
                leaks.append((lineno, m.group(1), line.strip()))
        if hyphenated_domain_re:
            for m in hyphenated_domain_re.finditer(line):
                leaks.append((lineno, m.group(1), line.strip()))
        if quoted_domain_re:
            for m in quoted_domain_re.finditer(line):
                leaks.append((lineno, m.group(0), line.strip()))
        if fixed_catalog_re.search(line):
            leaks.append((lineno, "fixed specialist catalog", line.strip()))
    return leaks


class TestCatalogParityHelpersUnit(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_falsy_and_excluded_agents(self):
        self.assertEqual(discover_agents(os.path.join(self.test_dir, "missing")), [])
        agents_dir = os.path.join(self.test_dir, "agents")
        for name in ("orchestrator", "agent-dev-base", "agent-default", "empty-dir"):
            os.makedirs(os.path.join(agents_dir, name), exist_ok=True)
            if name != "empty-dir":
                with open(os.path.join(agents_dir, name, "AGENT.md"), "w", encoding="utf-8") as handle:
                    handle.write(f"# {name}\n")
        discovered = discover_agents(agents_dir)
        self.assertEqual([name for name, _ in discovered], ["agent-default"])

    def test_resolve_readme_path_env_override_and_fallback(self):
        fake_root = Path(self.test_dir)
        resolved_unset, from_env_unset = resolve_readme_path(repo_root=fake_root, env={})
        self.assertEqual(resolved_unset, fake_root / "README.md")
        self.assertFalse(from_env_unset)

        resolved_blank, from_env_blank = resolve_readme_path(
            repo_root=fake_root,
            env={README_ENV_VAR: "   "},
        )
        self.assertEqual(resolved_blank, fake_root / "README.md")
        self.assertFalse(from_env_blank)

        tilde_resolved, tilde_from_env = resolve_readme_path(
            repo_root=fake_root,
            env={README_ENV_VAR: " ~/custom/README.md "},
        )
        self.assertEqual(tilde_resolved, Path("~/custom/README.md").expanduser())
        self.assertTrue(tilde_from_env)

        explicit_path = fake_root / "alt-README.md"
        explicit_resolved, explicit_from_env = resolve_readme_path(
            repo_root=fake_root,
            env={README_ENV_VAR: str(explicit_path)},
        )
        self.assertEqual(explicit_resolved, explicit_path)
        self.assertTrue(explicit_from_env)

    def test_inheritance_detection_boundaries(self):
        self.assertFalse(declares_extends_dev_base("# Agent\n> **ID:** `agent-git`\n"))
        self.assertFalse(has_standard_extends_header("# Agent\n> **EXTENDS:** `~/.gemini/agents/agent-dev-base/AGENT.md`\n"))
        self.assertTrue(declares_extends_dev_base("# Agent\n> **EXTENDS:** `~/.gemini/agents/agent-dev-base/AGENT.md`\n"))
        standard = f"# Agent\n\n{STANDARD_EXTENDS_PREFIX} — Leia\n"
        self.assertTrue(declares_extends_dev_base(standard))
        self.assertTrue(has_standard_extends_header(standard))

    def test_dev_base_scope_parsing(self):
        dev_base_md = (
            "# Base (`agent-dev-base`)\n"
            "> **Escopo:** SSOT para `agent-qa`, `agent-rust`.\n"
            "---\n"
        )
        self.assertEqual(extract_dev_base_scope_agents(dev_base_md), {"agent-qa", "agent-rust"})

    def test_is_agent_registered_in_core_patterns(self):
        self.assertFalse(is_agent_registered_in_core("", "agent-qa"))
        self.assertFalse(is_agent_registered_in_core("- **`rust`**: desc\n", "agent-qa"))
        self.assertTrue(is_agent_registered_in_core("- **`qa`**: desc\n", "agent-qa"))
        self.assertTrue(is_agent_registered_in_core("- **`agent-qa`**: desc\n", "agent-qa"))
        self.assertTrue(is_agent_registered_in_core("- (`~/.gemini/agents/agent-qa/AGENT.md`)\n", "agent-qa"))

    def test_parse_directory_tsv_schema_and_registration(self):
        agent_md = Path(self.test_dir) / "agent-qa" / "AGENT.md"
        agent_md.parent.mkdir(parents=True)
        agent_md.write_text("# qa\n", encoding="utf-8")
        self.assertEqual(parse_directory_tsv(""), ([], ["invalid header"]))
        self.assertEqual(parse_directory_tsv("domain\tkind\n"), ([], ["invalid header"]))
        content = (
            f"{DIRECTORY_TSV_HEADER}\n"
            "global\tglobal\t-\t-\t-\tGlobal\n"
            f"qa\tspecialist\t{agent_md}\tdev-base\tt1\tQA\n"
            "\n"
            "proj:x\tproject\t-\t-\tt\tX\n"
        )
        rows, errors = parse_directory_tsv(content)
        self.assertEqual(errors, [])
        self.assertEqual(len(rows), 3)
        self.assertTrue(is_agent_registered_in_directory(rows, "agent-qa"))
        self.assertFalse(is_agent_registered_in_directory(rows, "agent-rust"))
        path_only = [["other-name", "specialist", str(agent_md), "-", "-", "-"]]
        self.assertTrue(is_agent_registered_in_directory(path_only, "agent-qa"))
        bad = (
            f"{DIRECTORY_TSV_HEADER}\n"
            "a\tspecialist\t~/nope/agent-a/AGENT.md\t-\t-\t-\n"
            "b\tweird\t-\t-\t-\t-\n"
            "c\tproject\t-\t-\n"
        )
        _, bad_errors = parse_directory_tsv(bad)
        self.assertEqual(len(bad_errors), 3)

    def test_specialist_leak_detector(self):
        clean = (
            "Arquitetura com orchestrator, DIRECTORY.tsv, CORE.md e agentes especialistas.\n"
            "Subagentes usam <agent-id>/AGENT.md e proj:<repo> para projetos locais.\n"
            "Suporta multi-agent, git commit e python3.\n"
        )
        self.assertEqual(
            find_specialist_leaks_in_text(clean, BASELINE_SPECIALIST_DOMAINS, BASELINE_PROJECT_SLUGS),
            [],
        )

        leaky = (
            "Use agent-git e agent-qa ou `rust` e fromsoft-modding.\n"
            "Projeto proj:strix e 22 Agentes Especialistas.\n"
        )
        leaks = find_specialist_leaks_in_text(leaky, BASELINE_SPECIALIST_DOMAINS, BASELINE_PROJECT_SLUGS)
        reasons = {reason for _, reason, _ in leaks}
        self.assertIn("agent-git", reasons)
        self.assertIn("agent-qa", reasons)
        self.assertIn("`rust`", reasons)
        self.assertIn("fromsoft-modding", reasons)
        self.assertIn("proj:strix", reasons)
        self.assertIn("strix", reasons)
        self.assertIn("fixed specialist catalog", reasons)


class TestRepositoryCatalogParity(unittest.TestCase):

    def setUp(self):
        self.agents_dir = REPO_ROOT / "agents"
        self.readme_path, self.readme_from_env = resolve_readme_path()
        self.core_path = REPO_ROOT / "memory" / "CORE.md"
        self.directory_tsv_path = self.agents_dir / "DIRECTORY.tsv"
        self.dev_base_path = self.agents_dir / "agent-dev-base" / "AGENT.md"
        self.discovered = discover_agents(self.agents_dir)
        self.specialist_domains, self.project_slugs = collect_forbidden_identifiers(
            self.directory_tsv_path,
            self.agents_dir,
        )

    def _require_readme_content(self) -> str:
        if self.readme_from_env:
            self.assertTrue(
                self.readme_path.is_file(),
                f"{README_ENV_VAR} points to missing file: {self.readme_path}",
            )
            return read_text(self.readme_path)
        if not self.readme_path.is_file():
            self.skipTest(
                f"README.md not visible at {self.readme_path} (hidden by sandbox or absent; set {README_ENV_VAR} to override)"
            )
        return read_text(self.readme_path)

    def test_readme_resolution_respects_env_and_sandbox_gracefully(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            case = TestRepositoryCatalogParity("test_public_readmes_have_zero_specialist_or_project_leaks")
            case.agents_dir = Path(tmpdir) / "agents"
            case.core_path = Path(tmpdir) / "CORE.md"
            case.dev_base_path = case.agents_dir / "agent-dev-base" / "AGENT.md"
            case.discovered = []

            case.readme_path, case.readme_from_env = resolve_readme_path(
                repo_root=Path(tmpdir),
                env={README_ENV_VAR: str(Path(tmpdir) / "missing-env.md")},
            )
            with self.assertRaises(AssertionError):
                case._require_readme_content()

            case.readme_path, case.readme_from_env = resolve_readme_path(
                repo_root=Path(tmpdir),
                env={},
            )
            with self.assertRaises(unittest.SkipTest):
                case._require_readme_content()

            valid_readme = Path(tmpdir) / "override.md"
            valid_readme.write_text("# Override\n", encoding="utf-8")
            case.readme_path, case.readme_from_env = resolve_readme_path(
                repo_root=Path(tmpdir),
                env={README_ENV_VAR: str(valid_readme)},
            )
            self.assertEqual(case._require_readme_content(), "# Override\n")

    def test_directory_tsv_schema_when_present(self):
        if not self.directory_tsv_path.is_file():
            self.skipTest("DIRECTORY.tsv absent in clean CI environment")
        rows, errors = parse_directory_tsv(read_text(self.directory_tsv_path))
        self.assertEqual(errors, [], f"DIRECTORY.tsv schema errors: {errors}")
        self.assertTrue(any(cells[0] == "global" and cells[1] == "global" for cells in rows))

    def test_agents_registered_in_directory_when_present(self):
        if self.directory_tsv_path.is_file():
            rows, _ = parse_directory_tsv(read_text(self.directory_tsv_path))
            missing = [name for name, _ in self.discovered if not is_agent_registered_in_directory(rows, name)]
            self.assertEqual(missing, [], f"Agents missing in DIRECTORY.tsv: {missing}")
            return
        if not self.core_path.is_file():
            self.skipTest("DIRECTORY.tsv and CORE.md absent in clean CI environment")
        core_content = read_text(self.core_path)
        missing = [name for name, _ in self.discovered if not is_agent_registered_in_core(core_content, name)]
        self.assertEqual(missing, [], f"Agents missing in CORE.md (fallback): {missing}")

    def test_extending_agents_parity_with_dev_base_when_present(self):
        extending_agents: set[str] = set()
        independent_local_agents: set[str] = set()
        for name, agent_md_path in self.discovered:
            content = read_text(agent_md_path)
            if declares_extends_dev_base(content):
                extending_agents.add(name)
                self.assertTrue(
                    has_standard_extends_header(content),
                    f"{name}/AGENT.md does not use standardized HERANÇA OBRIGATÓRIA header",
                )
            elif name != "agent-default":
                independent_local_agents.add(name)

        if extending_agents or self.dev_base_path.is_file():
            self.assertTrue(self.dev_base_path.is_file(), "agent-dev-base/AGENT.md not found")
            dev_base_scope_agents = extract_dev_base_scope_agents(read_text(self.dev_base_path))
            missing_in_dev_base = sorted(extending_agents - dev_base_scope_agents)
            self.assertEqual(
                missing_in_dev_base,
                [],
                f"Extending agents missing in agent-dev-base/AGENT.md scope: {missing_in_dev_base}",
            )
            unexpected_in_dev_base = sorted(dev_base_scope_agents - extending_agents)
            self.assertEqual(
                unexpected_in_dev_base,
                [],
                f"Agents listed in agent-dev-base/AGENT.md scope without EXTENDS declaration: {unexpected_in_dev_base}",
            )
            false_positive_independent = sorted(independent_local_agents & dev_base_scope_agents)
            self.assertEqual(
                false_positive_independent,
                [],
                f"Independent agents unexpectedly listed in agent-dev-base/AGENT.md scope: {false_positive_independent}",
            )

    def test_public_readmes_have_zero_specialist_or_project_leaks(self):
        self._require_readme_content()
        for rel_path in PUBLIC_DOC_FILES:
            doc_path = REPO_ROOT / rel_path
            self.assertTrue(doc_path.is_file(), f"Missing i18n public documentation: {rel_path}")
            content = read_text(doc_path)
            self.assertIn("DIRECTORY.tsv", content, f"{rel_path} must reference DIRECTORY.tsv generically")
            leaks = find_specialist_leaks_in_text(
                content,
                self.specialist_domains,
                self.project_slugs,
            )
            self.assertEqual(
                leaks,
                [],
                f"Specialist/project leaks detected in {rel_path}: {leaks[:5]}",
            )

    def test_core_base_files_are_specialist_agnostic(self):
        for rel_path in CORE_BASE_FILES:
            fpath = REPO_ROOT / rel_path
            if not fpath.is_file():
                continue
            leaks = find_specialist_leaks_in_text(
                read_text(fpath),
                self.specialist_domains,
                self.project_slugs,
            )
            self.assertEqual(
                leaks,
                [],
                f"Specialist/project leaks detected in {rel_path}: {leaks[:5]}",
            )

        mem_path = REPO_ROOT / "memory" / "mem"
        if mem_path.is_file():
            leaks = find_specialist_leaks_in_text(
                read_text(mem_path),
                self.specialist_domains,
                self.project_slugs,
                allow_mem_runtime_refs=True,
            )
            self.assertEqual(
                leaks,
                [],
                f"Specialist/project leaks detected in memory/mem: {leaks[:5]}",
            )


if __name__ == "__main__":
    unittest.main()
