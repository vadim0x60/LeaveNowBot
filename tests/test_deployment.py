from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_github_workflow_only_tests_and_lints() -> None:
    workflow = (ROOT / ".github/workflows/ci.yml").read_text()

    assert "uv run pytest -q" in workflow
    assert "uv run ruff check" in workflow
    for forbidden in ("amp boxes deploy", "gcloud", "terraform", "id-token: write", "deploy:"):
        assert forbidden not in workflow
