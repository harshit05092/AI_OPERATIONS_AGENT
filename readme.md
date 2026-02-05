# 🤖 Github contribution Agent (Autonomous SRE)

An intelligent, multi-agent system designed to act as an autonomous github contribution agent. It uses a Planner-Executor-Verifier architecture to audit GitHub repositories, check system status, and identify critical security vulnerabilities or bugs without human intervention.

#### Live Demo

https://aioperationsagent-7xespz7d7cjjwpxqkgn82k.streamlit.app/

## 🏗️ Architecture

This system uses **LangGraph** to orchestrate a stateful workflow between three specialized agents:

1.  **🔵 Planner Agent:** Analyzes the user's natural language request and generates a strict JSON execution plan using a Large Language Model (Llama 3.3 or GPT-4). It ensures all required arguments (like `repo_name`) are present.
2.  **🟠 Executor Agent:** Executes the plan using **Parallel Processing**. It runs system checks sequentially but fires API calls for Health, Security, and Bug Scanning simultaneously to reduce latency by ~50%.
3.  **🟢 Verifier Agent:** Acts as a Quality Gate. It reviews the raw data, auto-corrects failures (Self-Correction Loop), and formats the final output into a professional Markdown report with clickable links.

## 🛠️ Tech Stack

*   **Orchestration:** LangChain & LangGraph
*   **LLM Engine:** Groq (Llama-3.3-70b)
*   **Backend:** FastAPI
*   **Frontend:** Streamlit
*   **Deployment:** Render
*   **Concurrency:** Python `ThreadPoolExecutor` for parallel tool execution

---

## 🚀 Setup Instructions

### 1. Prerequisites
*   Python 3.10+
*   [uv](https://github.com/astral-sh/uv) (Recommended for fast package management) or pip.
*   A GitHub Account (for the Token).
*   A Groq API Key (for the free Llama 3.3 model).

### 2. Clone & Install

    Bash

    git clone https://github.com/harshit05092/AI_OPERATIONS_AGENT.git

### 3. cd into the directory

    cd AI_OPERATIONS_AGENT

### 4. Install dependencies using uv (fastest)

    uv pip install -r requirements.txt

### OR using standard pip

    pip install -r requirements.txt

### 5. --- REQUIRED ---
Get your free key at: https://console.groq.com/keys
Get the github token from your github account settings

Add your key to the .env file

    GROQ_API_KEY="gsk_your_key_here_xxxxxxxxxxxxx"
    GITHUB_TOKEN="github_patxxxxxxxxxxxxxxxxx"

### Step 1: Start the Backend API

    Bash    

    uvicorn main:app --reload

You should see: 

    INFO: Uvicorn running on http://0.0.0.0:8000

Swagger Docs available at: http://localhost:8000/docs

# 🔌 Integrated APIs
* **GitHub REST API:** Used for fetching commits, issues, and file contents (api.github.com).
* **GitHub Community Profile API:** Used for security policy and license auditing.
* **GitHub Status API:** Used to check if GitHub itself is online (githubstatus.com).
* **Groq API:** Used for the reasoning engine (Llama 3.3).


# ⚠️ Limitations & Trade-offs
* **Rate Limits:** The GitHub API has a limit of 5,000 requests/hour for authenticated users. Scanning very large repos with 1000+ issues might hit this limit.
* **Context Window:** The agent retrieves the top 20-50 critical issues. If a repo has 500 critical bugs, the LLM context window might truncate the list.
* **ReadOnly:** This agent is currently Read-Only. It can diagnose issues but cannot auto-fix code or close issues (safety design choice).

### Example queries 

#### 1. Check system status and analyze adenhq/hive
#### 2. Scan scikit-learn/scikit-learn for critical issues and summarize them.
#### 3. Is the repository jquery/jquery still active?
#### 4. Check the security policy for the repo a-repo-that-does-not-exist-123




