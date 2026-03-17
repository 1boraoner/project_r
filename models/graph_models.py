from pydantic import BaseModel, model_validator
from typing import TypedDict, Optional, Any, Dict, List, Annotated, Literal, Union
import operator
from typing import Dict as TypingDict

class TriageModel(BaseModel):
    file_name:str
    classification:Literal['SELF_CONTAINED', 'NEEDS_CONTEXT']
    risk_level:Literal['LOW', 'MEDIUM', 'HIGH']
    reasoning:str
    review_focus:str

class FileReviewTask(BaseModel):
    file_name: str
    git_diff: str
    triage_plan: Union[TriageModel, Dict[str, TriageModel]]

    @model_validator(mode="before")
    @classmethod
    def format_triage_plan(cls, data: dict) -> dict:
        # Wraps the incoming TriageModel under its file_name key,
        # so triage_plan is always stored as {file_name: TriageModel}.
        triage = data.get("triage_plan")
        file_name = data.get("file_name")
        if isinstance(triage, TriageModel):
            data["triage_plan"] = {file_name: triage}
        return data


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
    pr_number: Optional[int] = None  # if set, fetch this specific PR; otherwise fetch latest
    repo_root: str = ""
    prs: List[PRData] = []
    triage_plan: Annotated[list[FileReviewTask], operator.add] = []
    context_per_file: Annotated[List[Dict[str, str]], operator.add] = []
    

class GrepSearches(BaseModel):
    grep_pattern: str
    file_glob: str           # e.g. "*.py", "src/**/*.ts" — narrows search scope
    reasoning: str           # which part of review_focus this search serves
    case_insensitive: bool = False

class ContentGatheringStateModel(BaseModel):
    file_path:str
    git_diff:str
    file_triage: TriageModel
    grep_searches: List[GrepSearches] = []
    gathered_files: List[Dict[str, str]] = []
    final_context_to_use: str = ""
    context_per_file: List[Dict[str, str]] = []  # shared key — LangGraph merges this back into parent