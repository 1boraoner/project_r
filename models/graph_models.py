from pydantic import BaseModel
from typing import TypedDict, Optional, Any, Dict, List

class FileReviewTask(TypedDict):
    file_name:str
    git_diff :str
    triage_plan: Dict[str, Any]



class PRReviewStateModel(BaseModel):
    pr_diff: Dict[str, str] # file_name: unitified git diff
    pr_metadata: Dict[str, str] # pr_number, iteration_id, pr_owner etc.
    repo_root: str

    triage_plan: List[FileReviewTask] = None