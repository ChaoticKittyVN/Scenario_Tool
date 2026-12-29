from pathlib import Path
import subprocess

import pytest

from tools import sync_agent_tools as sync


def git(root, *args):
    subprocess.run(["git", "-C", str(root), "-c", "user.name=Test", "-c", "user.email=test@example.org",
                    "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)


def commit(root):
    git(root, "add", "agent_tools", sync.ROOTS["skill"], ":(exclude)agent_tools/private.py")
    git(root, "commit", "-m", "fixture")


@pytest.fixture
def repos(tmp_path):
    source, project = tmp_path / "upstream", tmp_path / "项目 仓库"
    for folder in (source, project):
        folder.mkdir()
        git(folder, "init")
    (source / "agent_tools").mkdir()
    (source / "agent_tools/__main__.py").write_bytes(b"# v1\n")
    (source / "agent_tools/requirements.txt").write_bytes(b"pandas\n")
    (source / sync.ROOTS["skill"]).mkdir(parents=True)
    (source / sync.ROOTS["skill"] / "SKILL.md").write_bytes(b"v1\n")
    commit(source)
    (source / "agent_tools/private.py").touch()
    (project / "config.yaml").touch()
    (project / "generate_scenario.py").touch()
    (project / "core").mkdir()
    (project / "core/sentence_generator_manager.py").write_text(
        "class SentenceGeneratorManager:\n    def load(self): pass\n    def get_validate_params(self): pass\n"
    )
    (project / ".gitignore").write_text("/.agents/\n")
    return source, project


def test_excel_example_keeps_binary_line_endings(repos):
    source, project = repos
    name = "agent_tools/example-demo.xlsx"
    data = b"PK\x03\x04\x00\xff\r\n"
    (source / name).write_bytes(data)
    commit(source)
    assert sync.sync(*repos, apply=True)["status"] == "installed"
    assert (project / name).read_bytes() == data
    (project / name).write_bytes(data.replace(b"\r\n", b"\n"))
    assert sync.sync(*repos)["conflicts"] == [{"path": name, "reason": "local_change"}]


def test_preview_install_and_selective_upgrade(repos):
    source, project = repos
    preview = sync.sync(*repos)
    assert preview["ignored"] == [sync.ROOTS["skill"] + "/SKILL.md"]
    assert not (project / ".agents").exists() and not (project / "agent_tools").exists()
    assert sync.sync(*repos, apply=True)["status"] == "installed"
    assert not (project / "agent_tools/private.py").exists()
    entry = project / "agent_tools/__main__.py"
    entry.write_bytes(b"# v1\r\n")
    assert sync.sync(*repos, apply=True)["status"] == "current"
    (source / "agent_tools/__main__.py").write_bytes(b"# v2\n")
    (source / sync.ROOTS["skill"] / "SKILL.md").write_bytes(b"v2\n")
    commit(source)
    result = sync.sync(*repos, component="tools", apply=True)
    assert entry.read_bytes() == b"# v2\n"
    assert (Path(result["backup"]) / "before/agent_tools/__main__.py").read_bytes() == b"# v1\r\n"
    assert (project / sync.ROOTS["skill"] / "SKILL.md").read_bytes() == b"v1\n"
    assert sync.sync(*repos, component="skill", apply=True)["status"] == "installed"
    assert sync.sync(*repos)["status"] == "current"


def test_customizations_block_whole_batch(repos):
    source, project = repos
    folder = project / "agent_tools"
    folder.mkdir()
    entry = folder / "__main__.py"
    entry.write_bytes(b"# mine")
    assert sync.sync(*repos, apply=True)["status"] == "blocked"
    assert not (project / sync.MANIFEST).exists()
    entry.write_bytes(b"# v1\n")
    sync.sync(*repos, apply=True)
    entry.write_bytes(b"# changed")
    (source / "agent_tools/new.py").touch()
    commit(source)
    assert sync.sync(*repos, apply=True)["status"] == "blocked"
    assert not (folder / "new.py").exists() and entry.read_bytes() == b"# changed"


def test_failed_upgrade_restores_previous_version(repos, monkeypatch):
    source, project = repos
    sync.sync(*repos, apply=True)
    baseline = (project / sync.MANIFEST).read_bytes()
    original = (project / "agent_tools/__main__.py").read_bytes()
    (source / "agent_tools/__main__.py").write_bytes(b"# v2\n")
    commit(source)
    replace = Path.replace

    def fail_manifest(self, target):
        if target == project / sync.MANIFEST:
            raise PermissionError("fixture")
        return replace(self, target)

    monkeypatch.setattr(Path, "replace", fail_manifest)
    with pytest.raises(PermissionError):
        sync.sync(*repos, apply=True)
    assert (project / "agent_tools/__main__.py").read_bytes() == original
    assert (project / sync.MANIFEST).read_bytes() == baseline


def test_rollback_removes_only_upstream_additions_and_keeps_project_files(repos):
    source, project = repos
    old = sync.sync(*repos, apply=True)["revision"]
    (source / "agent_tools/doctor.py").write_bytes(b"# new\n")
    (source / "VERSION").write_text("0.11.0\n")
    git(source, "add", "VERSION")
    commit(source)
    assert sync.sync(*repos, apply=True)["versions"] == {"tools": "0.11.0", "skill": "0.11.0"}
    tool = project / "agent_tools/doctor.py"
    custom = project / "agent_tools/local.py"
    custom.write_bytes(b"# mine")
    preview = sync.sync(*repos, rollback=old)
    assert preview["remove"] == ["agent_tools/doctor.py"] and tool.is_file()
    tool.write_bytes(b"# modified")
    assert sync.sync(*repos, rollback=old, apply=True)["status"] == "blocked"
    assert tool.read_bytes() == b"# modified"
    tool.write_bytes(b"# new\n")
    result = sync.sync(*repos, rollback=old, apply=True)
    assert not tool.exists() and custom.read_bytes() == b"# mine"
    assert (Path(result["backup"]) / "before/agent_tools/doctor.py").read_bytes() == b"# new\n"
    assert sync.sync(*repos, rollback=old)["status"] == "current"


def test_init_project_preserves_existing_team_rules(repos):
    project = repos[1]
    entry = project / "AGENTS.md"
    entry.write_bytes(b"custom")
    settings = {"project_id": "ferry-team", "title": "末班船"}
    preview = sync.sync(*repos, **settings)
    skill = project / ".agents/skills/ferry-team/SKILL.md"
    assert preview["preserved"] == ["AGENTS.md"] and not skill.exists()
    sync.sync(*repos, apply=True, **settings)
    assert entry.read_bytes() == b"custom"
    assert "末班船" in skill.read_text(encoding="utf-8")
    assert (project / "制作规范.md").is_file()
    skill.write_bytes(b"our edits")
    assert sync.sync(*repos, apply=True, **settings)["status"] == "current"
    assert skill.read_bytes() == b"our edits"
    with pytest.raises(ValueError):
        sync.sync(*repos, project_id="../other", apply=True)
