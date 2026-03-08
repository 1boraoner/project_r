import os
from dotenv import load_dotenv
import json_repair
import json
from pprint import pprint
import asyncio
load_dotenv()



from git_utils import get_mock_pr_data
from models.graph_models import *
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



async def main():
    memory = InMemorySaver()
    config: RunnableConfig = {"configurable": {"thread_id": "2"}}
    graph = dummy_workflow.compile(checkpointer=memory)

    state = await graph.ainvoke(PRReviewStateModel(pr_diff=get_mock_pr_data(),
                                                   pr_metadata={"PR_TITLE": "Fix and addition",
                                                                "BRANCH_NAME": "feature branch"},
                                                   repo_root=""
                                                   ), config)
    execution_history = list(graph.get_state_history(config))
    with open(f"./outputs/execution_history_checkpoint_id_{config["configurable"]["thread_id"]}.json", "w") as fp:
        json.dump(execution_history, fp, indent=4)

if __name__ == "__main__":
    asyncio.run(main())
