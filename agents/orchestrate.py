import os
import sys
import json
from typing import TypedDict, List, Literal, Annotated
from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor, as_completed
# Pydantic for Structured Output
from pydantic import BaseModel, Field

# LangGraph & LangChain imports
from langgraph.graph import StateGraph, END
from langchain_groq import ChatGroq
from langchain_core.messages import SystemMessage, HumanMessage

# --- IMPORT TOOLS ---
# Ensure we can find the 'tools' folder
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(base_dir, "tools"))
from ops_tool import (
        check_system_status, 
        get_critical_issues, 
        check_repo_health, 
        check_security_policy
    )
# Load env
load_dotenv()
if not os.getenv("GROQ_API_KEY"):
    print("Error: GROQ_API_KEY not found.")
    sys.exit(1)

# 1. DEFINITIONS FOR STRUCTURED OUTPUT 

class ToolCall(BaseModel):
    """Represents a single step in the plan."""
    tool: Literal["check_system_status", "get_critical_issues", "check_repo_health", "check_security_policy"]
    args: dict = Field(default_factory=dict, description="Arguments for the tool (e.g. {'repo_name': 'x'})")

class Plan(BaseModel):
    """The full execution plan."""
    steps: List[ToolCall]

# 2. STATE DEFINITION 

class AgentState(TypedDict):
    user_query: str
    plan: List[ToolCall]    # Stores Pydantic objects
    execution_results: dict
    final_answer: str

# 3. THE ORCHESTRATOR CLASS 

class DevOpsOrchestrator:
    def __init__(self):
        """Initialize the LLM and build the graph."""
        self.llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0)
        # We build the workflow immediately upon instantiation
        self.app = self._build_workflow()

    def _build_workflow(self):
        """
        Constructs the StateGraph logic.
        This wires the nodes together: Planner -> Executor -> Verifier.
        """
        # 1. Initialize the Graph with our State
        workflow = StateGraph(AgentState)

        # 2. Add the Nodes (The Agents)
        workflow.add_node("planner", self.planner_agent)
        workflow.add_node("executor", self.executor_agent)
        workflow.add_node("verifier", self.verifier_agent)

        # 3. Connect the Edges (Define the flow)
        # Start at Planner
        workflow.set_entry_point("planner")
        
        # Planner -> Executor
        workflow.add_edge("planner", "executor")
        
        # Executor -> Verifier
        workflow.add_edge("executor", "verifier")
        
        # Verifier -> END (Done)
        workflow.add_edge("verifier", END)

        # 4. Compile the Graph into a Runnable Application
        return workflow.compile()

    # NODE 1: PLANNER AGENT 
    def planner_agent(self, state: AgentState):
        print("\n🔵 [PLANNER] Analyzing request...")
        query = state["user_query"]

        system_prompt = """
        You are a Senior DevOps Planner.
        
        ### Goal
        Create an execution plan to answer the user's query using the available tools.

        ### Available Tools
        1. `check_system_status`: Checks if GitHub is online. (No arguments required)
        2. `check_repo_health`: Checks if a repo is active/abandoned. **Requires 'repo_name'**.
        3. `check_security_policy`: Checks for security files. **Requires 'repo_name'**.
        4. `get_critical_issues`: Scans for bugs. **Requires 'repo_name'**.

        ### CRITICAL INSTRUCTION ON ARGUMENTS
        If the user mentions a repository (e.g., "adenhq/hive", "facebook/react"), you **MUST** extract it and include it in the `args` dictionary for every tool that needs it.
        
         WRONG:
        {"tool": "check_repo_health", "args": {}}
        
         CORRECT:
        {"tool": "check_repo_health", "args": {"repo_name": "adenhq/hive"}}

        ### Execution Plan
        Step 1: check_system_status
        Step 2: check_repo_health (with repo_name)
        Step 3: check_security_policy (with repo_name)
        Step 4: get_critical_issues (with repo_name)
        """

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=query)
        ]

        # USE STRUCTURED OUTPUT
        planner_llm = self.llm.with_structured_output(Plan, method="function_calling")
        
        try:
            plan_obj = planner_llm.invoke(messages)
            return {"plan": plan_obj.steps}
        except Exception as e:
            print(f"Planner Error: {e}")
            return {"plan": []}

    # NODE 2: EXECUTOR AGENT 
    def executor_agent(self, state: AgentState):
        print("\n [EXECUTOR] Running tools...")
        plan = state["plan"]
        results = {}
        
        # 1. FAIL FAST: If plan is empty, stop.
        if not plan:
            return {"execution_results": {"error": "Plan was empty"}}

        # 2. SEPARATE TOOLS: Critical sequential tools vs. Parallelizable tools
        sequential_tools = ["check_system_status"]
        parallel_tools = ["check_repo_health", "check_security_policy", "get_critical_issues"]
        
        tool_map = {
            "check_system_status": check_system_status,
            "get_critical_issues": get_critical_issues,
            "check_repo_health": check_repo_health,
            "check_security_policy": check_security_policy
        }

        # --- PHASE A: Run Sequential Checks First (Safety Gates) ---
        for step in plan:
            if step.tool in sequential_tools and step.tool in tool_map:
                print(f"   running > {step.tool} (Sequential)")
                try:
                    # Run immediately
                    if hasattr(tool_map[step.tool], "invoke"):
                         output = tool_map[step.tool].invoke(step.args)
                    else:
                         output = tool_map[step.tool](**step.args)
                    
                    results[step.tool] = output

                    # STOP if System is Down
                    if step.tool == "check_system_status":
                         status = output.get("status") if isinstance(output, dict) else ""
                         if status == "error":
                             results["error"] = "CRITICAL: System is reported DOWN. Aborting."
                             return {"execution_results": results}

                except Exception as e:
                    results[step.tool] = f"Error: {e}"

        # --- PHASE B: Run Inspection Tools in PARALLEL ---
        # We collect all steps that need to run in parallel
        parallel_steps = [s for s in plan if s.tool in parallel_tools and s.tool in tool_map]
        
        if parallel_steps:
            print(f"   🚀 Triggering {len(parallel_steps)} tools in parallel...")
            
            # ThreadPoolExecutor runs blocking functions in separate threads
            with ThreadPoolExecutor(max_workers=3) as executor:
                # 1. Submit all tasks to the pool
                # We map the 'future' object back to the tool name so we know who finished
                future_to_tool = {}
                for step in parallel_steps:
                    tool_func = tool_map[step.tool]
                    
                    # Handle both LangChain @tool and raw functions
                    if hasattr(tool_func, "invoke"):
                        future = executor.submit(tool_func.invoke, step.args)
                    else:
                        future = executor.submit(tool_func, **step.args)
                    
                    future_to_tool[future] = step.tool
                
                # 2. Collect results as they finish
                for future in as_completed(future_to_tool):
                    tool_name = future_to_tool[future]
                    try:
                        data = future.result()
                        results[tool_name] = data
                        print(f"   ✅ {tool_name} finished.")
                    except Exception as e:
                        print(f"   ❌ {tool_name} failed: {e}")
                        results[tool_name] = f"Error: {e}"

        return {"execution_results": results}

    # NODE 3: VERIFIER AGENT 
    def verifier_agent(self, state: AgentState):
        print("\n [VERIFIER] Formatting report...")
        results = state["execution_results"]
        query = state["user_query"]

        system_prompt = """
        You are a Senior DevOps Auditor.
        Your goal is to provide a comprehensive and actionable report based on the raw tool data.

        ### Report Structure:
        1. **System Status**: (Online/Offline)
        2. **Repository Health**: Determine if Active, Stale, or Abandoned based on the last commit date.
        3. **Security Audit**: Check for Security Policy and License presence.
        4. **Critical Issues Report**:
           - State the total count of critical bugs found.
           - **List ALL critical issues provided in the data.** - For each issue, use this exact format:
             `[#ID] Title (Link)` - *Brief summary of the description*

        ### Important Rules:
        - If the repository is **Abandoned** (no commits in >1 year), add a clear **"DO NOT USE"** warning at the top.
        - Do not summarize the list of bugs; show every single one returned by the tool.
        - Ensure the links are clickable Markdown (e.g., `[Link Text](URL)`).
        Example of Correct Output:
        1. [#3393] MCP server crashes on startup ([View Issue](https://github.com/adenhq/hive/issues/3393)) - The server crashes...

        Ensure that the final output is strictly in markdown format.
        """

        tool_data_str = json.dumps(results, default=str)

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=f"Query: {query}\nTool Data: {tool_data_str}")
        ]

        response = self.llm.invoke(messages)
        return {"final_answer": response.content}

    # PUBLIC RUN METHOD 
    def run(self, query: str):
        """Entry point to run the agent."""
        return self.app.invoke({"user_query": query})

# MAIN EXECUTION
# if __name__ == "__main__":
#     print("---------------------------------------")
#     print("   AI OPS ASSISTANT (Class-Based)      ")
#     print("---------------------------------------")
    
#     # Instantiate the Orchestrator (Calls __init__ -> _build_workflow)
#     orchestrator = DevOpsOrchestrator()

#     default_query = "Check system status and analyze adenhq/hive for health, security, and bugs"
#     user_input = input(f"\nEnter request (Press Enter for default): ")
    
#     if not user_input:
#         user_input = default_query

#     print(f"\nProcessing: {user_input}")
    
#     # Run the full pipeline
#     result = orchestrator.run(user_input)

#     print("\n\n================ FINAL REPORT ================")
#     print(result["final_answer"])
#     print("==============================================")