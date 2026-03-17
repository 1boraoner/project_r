import os
import shutil
from dotenv import load_dotenv
import json_repair
import json
from pprint import pprint
import asyncio
load_dotenv()



import argparse
from git_utils import get_mock_pr_data, clone_repo_to_temp, get_latest_prs, get_pr_info
from models.graph_models import *
from logger import get_logger

log = get_logger(__name__)
#langchain imports
from langchain_groq import ChatGroq
from langchain_core.prompts import PromptTemplate, ChatPromptTemplate
from langchain_core.messages import HumanMessage, AIMessage, AnyMessage, SystemMessage

#langgraph imports
from langgraph.graph import MessagesState, START, END, StateGraph, add_messages
from langgraph.checkpoint.memory import InMemorySaver
from langchain_core.runnables import RunnableConfig
from langgraph.types import Send



llm = ChatGroq(
    model="openai/gpt-oss-120b",
    temperature=0.4,
    max_tokens=16000,
    reasoning_effort="medium",
    api_key= os.getenv("GROQ_API_KEY")
)

def merge_dicts(a:dict, b:dict) -> dict:
    return {**a, **b}


async def llm_call(llm, message):
    return await llm.ainvoke(message)

async def repo_setup_node(state: PRReviewStateModel):
    repo_url = f"https://github.com/{state.owner}/{state.repo}"
    log.info("repo_setup_node started", extra={"owner": state.owner, "repo": state.repo})

    if state.pr_number is not None:
        # Fetch a specific PR by number and wrap it in a list to match the prs field shape
        repo_path, pr_data = await asyncio.gather(
            asyncio.to_thread(clone_repo_to_temp, repo_url),
            asyncio.to_thread(get_pr_info, state.owner, state.repo, state.pr_number),
        )
        prs = [pr_data]
    else:
        # No PR number given — fall back to fetching the latest PR
        repo_path, prs = await asyncio.gather(
            asyncio.to_thread(clone_repo_to_temp, repo_url),
            asyncio.to_thread(get_latest_prs, state.owner, state.repo, 1),
        )

    log.info("repo_setup_node finished", extra={"repo_root": repo_path, "prs_fetched": len(prs)})
    return {"repo_root": repo_path, "prs": prs}


async def triage_decision_node(state:PRReviewStateModel):
    log.info("triage_decision_node started", extra={"pr_count": len(state.prs)})

    with open("./prompts/triage_prompt.md") as f:
        triage_system_prompt = f.read()

    pr_triage_plans: List[FileReviewTask] = []
    llm_inputs_as_list = []
    raw_inputs = []
    for pr in state.prs:
        for file_name, file_git_diff in pr["diff"].items():
            llm_input = {"PR_TITLE": pr["title"],
                        "BRANCH_NAME": pr["head_branch"],
                        "FILE_PATH": file_name,
                        "DIFF": file_git_diff}
            raw_inputs.append(llm_input)

            messages = [SystemMessage(content=triage_system_prompt), HumanMessage(content=str(llm_input))]
            llm_inputs_as_list.append(messages)

    log.info("triage_decision_node sending LLM requests", extra={"file_count": len(llm_inputs_as_list)})

    async with asyncio.TaskGroup() as tg:
        tasks = [tg.create_task(llm.ainvoke(message)) for message in llm_inputs_as_list]

    for res, file_info in zip(tasks, raw_inputs):
        model_triage_response = json_repair.loads(res.result().content)
        triage_results_for_file = TriageModel(file_name=file_info["FILE_PATH"],
                                              classification=model_triage_response.get("classification"),
                                              risk_level=model_triage_response.get("risk_level"),
                                              reasoning=model_triage_response.get("reasoning"),
                                              review_focus=model_triage_response.get("review_focus"))

        frt = FileReviewTask(file_name=file_info["FILE_PATH"],
                             git_diff=file_info["DIFF"],
                             triage_plan=triage_results_for_file)
        log.info("file triaged", extra={"file": file_info["FILE_PATH"], "result": triage_results_for_file})
        pr_triage_plans.append(frt)

    return {"triage_plan":pr_triage_plans}

async def dispatch_to_research_agent(state: PRReviewStateModel):
    tasks_to_dispatch = []
    tasks_no_research = []
    for task in state.triage_plan:
        if task.triage_plan[task.file_name].classification == "NEEDS_CONTEXT":
            tasks_to_dispatch.append(task)
        else:
            tasks_no_research.append(task)

    return [
        Send("research_agent", ContentGatheringStateModel(
            file_path=task.file_name,
            git_diff=task.git_diff,
            file_triage=task.triage_plan[task.file_name],
        ))
        for task in tasks_to_dispatch
    ]

async def cleanup_node(state: PRReviewStateModel):
    log.info("cleanup_node started", extra={"repo_root": state.repo_root})
    if state.repo_root:
        await asyncio.to_thread(shutil.rmtree, state.repo_root, ignore_errors=True)
    log.info("cleanup_node finished — repo deleted")
    return {}

async def research_agent_entry(state: ContentGatheringStateModel):
    log.info("research_agent_entry started", extra={"repo_root": state})
    return state

async def grep_query_generation_node(state: ContentGatheringStateModel):
    log.info("grep_query_generation_node started", extra={"file_path": state.file_path})

    with open("./prompts/grep_query_prompt.md") as f:
        system_prompt = f.read()

    llm_input = {
        "FILE_PATH": state.file_path,
        "RISK_LEVEL": state.file_triage.risk_level,
        "CLASSIFICATION_REASONING": state.file_triage.reasoning,
        "REVIEW_FOCUS": state.file_triage.review_focus,
        "DIFF": state.git_diff,
    }

    messages = [SystemMessage(content=system_prompt), HumanMessage(content=str(llm_input))]
    response = await llm.ainvoke(messages)

    raw = json_repair.loads(response.content)
    # json_repair may return a dict with a list inside if the model wraps the array
    if isinstance(raw, dict):
        raw = next(iter(raw.values()))

    grep_searches = [
        GrepSearches(
            grep_pattern=item["grep_pattern"],
            file_glob=item["file_glob"],
            reasoning=item["reasoning"],
            case_insensitive=item.get("case_insensitive", False),
        )
        for item in raw
    ]

    log.info(
        "grep_query_generation_node finished",
        extra={"file_path": state.file_path, "query_count": len(grep_searches)},
    )
    print(grep_searches)
    return {"grep_searches": grep_searches}

async def research_agent_exit(state: ContentGatheringStateModel):
    log.info("research_agent_exit finished", extra={"file_path": state.file_path})
    # Writes final_context_to_use into context_per_file as a list entry.
    # LangGraph sees context_per_file in both subgraph and parent state schemas
    # and uses operator.add on the parent to accumulate results from all parallel runs.
    return {"context_per_file": [{state.file_path: state.final_context_to_use}]}


context_gathering_flow = StateGraph(ContentGatheringStateModel)
context_gathering_flow.add_node("research_agent_entry", research_agent_entry)
context_gathering_flow.add_node("grep_query_generation_node", grep_query_generation_node)
context_gathering_flow.add_node("research_agent_exit", research_agent_exit)
context_gathering_flow.set_entry_point("research_agent_entry")
context_gathering_flow.add_edge("research_agent_entry", "grep_query_generation_node")
context_gathering_flow.add_edge("grep_query_generation_node", "research_agent_exit")
context_gathering_flow.add_edge("research_agent_exit", END)

context_gathering_subgraph = context_gathering_flow.compile()


pr_agent_flow = StateGraph(PRReviewStateModel)
pr_agent_flow.add_node("repo_setup_node", repo_setup_node)
pr_agent_flow.add_node("triage_decision_node", triage_decision_node)
pr_agent_flow.add_node("research_agent", context_gathering_subgraph)
pr_agent_flow.add_node("cleanup_node", cleanup_node)

pr_agent_flow.add_edge(START, "repo_setup_node")
pr_agent_flow.add_edge("repo_setup_node", "triage_decision_node")
pr_agent_flow.add_conditional_edges("triage_decision_node", dispatch_to_research_agent, ["research_agent"])
pr_agent_flow.add_edge("research_agent", "cleanup_node")
pr_agent_flow.add_edge("cleanup_node", END)



async def main():
    memory = InMemorySaver()
    config: RunnableConfig = {"configurable": {"thread_id": "2"}}
    graph = pr_agent_flow.compile(checkpointer=memory)
    with open("./outputs/graph_mermaid_diagram.png", "wb") as fp:
        fp.write(graph.get_graph().draw_mermaid_png())

    # state = await graph.ainvoke(PRReviewStateModel(owner="langchain-ai", repo="langchain"), config)
    # with open(f"./outputs/execution_history_checkpoint_id_{config["configurable"]["thread_id"]}.json", "w") as fp:
    #     json.dump(execution_history, fp, indent=4)

    async for state in graph.astream(PRReviewStateModel(owner="anomalyco", repo="opencode", pr_number=17593), config, stream_mode="updates"):

        print(state)
        print("-"*20, end="\n\n")



if __name__ == "__main__":
    asyncio.run(main())
