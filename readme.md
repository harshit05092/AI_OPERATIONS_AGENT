# 🤖 Github contribution Agent (Autonomous SRE)

An intelligent, multi-agent system designed to act as an autonomous Site Reliability Engineer (SRE). It uses a Planner-Executor-Verifier architecture to audit GitHub repositories, check system status, and identify critical security vulnerabilities or bugs without human intervention.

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
*   **Concurrency:** Python `ThreadPoolExecutor` for parallel tool execution

---

## 🚀 Setup Instructions

### 1. Prerequisites
*   Python 3.10+
*   [uv](https://github.com/astral-sh/uv) (Recommended for fast package management) or pip.
*   A GitHub Account (for the Token).
*   A Groq API Key (for the free Llama 3.3 model).

### 2. Clone & Install
git clone https://github.com/yourusername/ai-ops-agent.git
cd ai-ops-agent

# Install dependencies using uv (fastest)
uv pip install -r requirements.txt

# OR using standard pip
pip install -r requirements.txt

# --- REQUIRED ---
# Get your free key at: https://console.groq.com/keys
GROQ_API_KEY=gsk_your_key_here_xxxxxxxxxxxxx

Step 1: Start the Backend API
Open your first terminal window and run:

Bash
uv run python main.py
You should see: INFO: Uvicorn running on http://0.0.0.0:8000

Swagger Docs available at: http://localhost:8000/docs

