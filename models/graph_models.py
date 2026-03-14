from pydantic import BaseModel
from typing import TypedDict, Optional, Any, Dict, List, Annotated
import operator

class FileReviewTask(TypedDict):
    file_name:str
    git_diff :str
    triage_plan: Dict[str, Any]

class PRData(TypedDict):
    pr_number: int
    title: str
    body: str
    state:str
    author:str
    head_branch:str
    base_branch:str
    diff:dict[str, str]


class PRReviewStateModel(BaseModel):
    owner: str
    repo: str
    repo_root: str = ""
    prs: List[PRData] = []
    triage_plan: Annotated[list[FileReviewTask], operator.add] = None