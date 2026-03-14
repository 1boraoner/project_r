import asyncio
import pytest
from models.graph_models import PRReviewStateModel
from main import repo_setup_node


@pytest.mark.asyncio
async def test_repo_setup_node():
    state = PRReviewStateModel(owner="langchain-ai", repo="langchain")
    result = await repo_setup_node(state)

    assert result["repo_root"], "repo_root should be a non-empty path"
    assert len(result["prs"]) == 5, "should fetch exactly 5 PRs"

    for pr in result["prs"]:
        assert "pr_number" in pr
        assert "title" in pr
        assert "state" in pr
        assert "author" in pr
        assert "head_branch" in pr
        assert "base_branch" in pr
        assert "diff" in pr
        assert isinstance(pr["diff"], dict)
