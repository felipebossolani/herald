"""The scheduled run on GitHub Actions, .github/workflows/daily.yml, gets every variable Herald reads.

Each variable in .env.example is passed from the secret of the same name, nothing else is passed
from a secret, and the scheduling guide (in both languages) lists them all.
"""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
SECRET = re.compile(r"\$\{\{\s*secrets\.(\w+)\s*\}\}")
GUIDES = [ROOT / "docs/scheduling.md", ROOT / "docs/pt-BR/scheduling.md"]


def env_example() -> list[str]:
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    return re.findall(r"^([A-Z][A-Z0-9_]*)=", text, re.M)


def workflow_env() -> dict[str, str]:
    flow = yaml.safe_load((ROOT / ".github/workflows/daily.yml").read_text(encoding="utf-8"))
    return {k: str(v) for k, v in flow["jobs"]["briefing"]["env"].items()}


def test_Should_PassEveryEnvExampleVariable_When_DailyWorkflowRuns():
    env = workflow_env()
    missing = [v for v in env_example() if v not in env]
    assert not missing, f"daily.yml does not pass {missing}; add NAME: ${{{{ secrets.NAME }}}}"
    renamed = {v: env[v] for v in env_example() if SECRET.fullmatch(env[v].strip()) is None}
    renamed |= {v: s for v, s in env.items() if (m := SECRET.fullmatch(s.strip())) and m[1] != v}
    assert not renamed, f"pass each variable from the secret of the same name: {renamed}"


def test_Should_PassOnlyKnownVariables_When_WorkflowReadsASecret():
    from_secrets = {k for k, v in workflow_env().items() if SECRET.fullmatch(v.strip())}
    extra = sorted(from_secrets - set(env_example()))
    assert not extra, f"daily.yml passes {extra}, which .env.example does not list"


@pytest.mark.parametrize("guide", GUIDES, ids=lambda p: str(p.relative_to(ROOT)))
def test_Should_ListEverySecret_When_GuideExplainsGitHubActions(guide):
    text = guide.read_text(encoding="utf-8")
    missing = [v for v in env_example() if f"`{v}`" not in text]
    assert not missing, f"{guide.relative_to(ROOT)} does not list {missing}"
