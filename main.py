import os
import shutil
from dotenv import load_dotenv
import json_repair
import json
from pprint import pprint
import asyncio
load_dotenv()



from git_utils import get_mock_pr_data, clone_repo_to_temp, get_latest_prs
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



llm = ChatGroq(
    model="openai/gpt-oss-120b",
    temperature=0.4,
    max_tokens=2048,
    reasoning_effort="medium",
    api_key= os.getenv("GROQ_API_KEY")
)


async def llm_call(llm, message):
    return await llm.ainvoke(message)

async def repo_setup_node(state: PRReviewStateModel):
    repo_url = f"https://github.com/{state.owner}/{state.repo}"
    log.info("repo_setup_node started", extra={"owner": state.owner, "repo": state.repo})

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
        triage_results_for_file = json_repair.loads(res.result().content)
        frt = FileReviewTask(file_name=file_info["FILE_PATH"], git_diff=file_info["DIFF"], triage_plan=triage_results_for_file)
        log.info("file triaged", extra={"file": file_info["FILE_PATH"], "result": triage_results_for_file})
        pr_triage_plans.append(frt)

    log.info("triage_decision_node finished", extra={"triaged_files": len(pr_triage_plans)})
    return {"triage_plan":pr_triage_plans}


async def cleanup_node(state: PRReviewStateModel):
    log.info("cleanup_node started", extra={"repo_root": state.repo_root})
    if state.repo_root:
        await asyncio.to_thread(shutil.rmtree, state.repo_root, ignore_errors=True)
    log.info("cleanup_node finished — repo deleted")
    return {}


dummy_workflow = StateGraph(PRReviewStateModel)
dummy_workflow.add_node("repo_setup_node", repo_setup_node)
dummy_workflow.add_node("triage_decision_node", triage_decision_node)
dummy_workflow.add_node("cleanup_node", cleanup_node)

dummy_workflow.add_edge(START, "repo_setup_node")
dummy_workflow.add_edge("repo_setup_node", "triage_decision_node")
dummy_workflow.add_edge("triage_decision_node", "cleanup_node")
dummy_workflow.add_edge("cleanup_node", END)



async def main():
    memory = InMemorySaver()
    config: RunnableConfig = {"configurable": {"thread_id": "2"}}
    graph = dummy_workflow.compile(checkpointer=memory)
    with open("./outputs/graph_mermaid_diagram.png", "wb") as fp:
        fp.write(graph.get_graph().draw_mermaid_png())

    # state = await graph.ainvoke(PRReviewStateModel(owner="langchain-ai", repo="langchain"), config)
    # execution_history = list(graph.get_state_history(config))
    # with open(f"./outputs/execution_history_checkpoint_id_{config["configurable"]["thread_id"]}.json", "w") as fp:
    #     json.dump(execution_history, fp, indent=4)

    async for state in graph.astream(PRReviewStateModel(owner="langchain-ai", repo="langchain"), config, stream_mode="updates"):

        print(state)
        print("-"*20, end="\n\n")



if __name__ == "__main__":
    asyncio.run(main())
