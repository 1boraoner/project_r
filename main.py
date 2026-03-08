import os
from dotenv import load_dotenv
import json_repair
from pprint import pprint
import asyncio
load_dotenv()

from pydantic import BaseModel
from typing import TypedDict, Optional, Any, Dict, List

from git_utils import get_mock_pr_data

#langchain imports
from langchain_groq import ChatGroq
from langchain_core.prompts import PromptTemplate, ChatPromptTemplate
from langchain_core.messages import HumanMessage, AIMessage, AnyMessage, SystemMessage

#langgraph imports
from langgraph.graph import MessagesState, START, END, StateGraph, add_messages


class FileReviewTask(TypedDict):
    file_name:str
    git_diff :str
    triage_plan: Dict[str, Any]



class PRReviewStateModel(BaseModel):
    pr_diff: Dict[str, str] # file_name: unitified git diff
    pr_metadata: Dict[str, str] # pr_number, iteration_id, pr_owner etc.
    repo_root: str

    triage_plan: List[FileReviewTask] = None

llm = ChatGroq(
    model="openai/gpt-oss-120b",
    temperature=0.4,
    max_tokens=2048,
    reasoning_effort="medium",
    api_key= os.getenv("GROQ_API_KEY")
)


async def llm_call(llm, message):
    return await llm.ainvoke(message)

async def triage_decision_node(state:PRReviewStateModel):
    #llm_invocation
    with open("./prompts/triage_prompt.md") as f:
        triage_system_prompt = f.read()

    pr_triage_plans: List[FileReviewTask] = []
    llm_inputs_as_list = []
    raw_inputs = []
    for file_name, file_git_diff in state.pr_diff.items():
        llm_input = {"PR_TITLE": "Fix and addition",
                    "BRANCH_NAME": "feature branch",
                    "FILE_PATH": file_name,
                    "DIFF": file_git_diff}
        raw_inputs.append(llm_input)

        messages = [SystemMessage(content=triage_system_prompt), HumanMessage(content=str(llm_input))]
        llm_inputs_as_list.append(messages)

    async with asyncio.TaskGroup() as tg:
        tasks = [tg.create_task(llm.ainvoke(message)) for message in llm_inputs_as_list]

    for res, file_info in zip(tasks, raw_inputs):

        triage_results_for_file = json_repair.loads(res.result().content)
        frt = FileReviewTask(file_name=file_info["FILE_PATH"], git_diff=file_info["DIFF"], triage_plan=triage_results_for_file)
        pr_triage_plans.append(frt)

    return {"triage_plan":pr_triage_plans}



dummy_workflow = StateGraph(PRReviewStateModel)
dummy_workflow.add_node("triage_decision_node", triage_decision_node)

dummy_workflow.add_edge(START, "triage_decision_node")
dummy_workflow.add_edge("triage_decision_node", END)

graph = dummy_workflow.compile()


async def main():
    state = await graph.ainvoke(PRReviewStateModel(pr_diff=get_mock_pr_data(),
                                                   pr_metadata={"PR_TITLE": "Fix and addition",
                                                                "BRANCH_NAME": "feature branch"},
                                                   repo_root=""
                                                   ))
    pprint(state)


if __name__ == "__main__":
    asyncio.run(main())
