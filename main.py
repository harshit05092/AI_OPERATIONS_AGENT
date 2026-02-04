from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from agents.orchestrate import DevOpsOrchestrator


app = FastAPI(
    title="DevOps AI Agent API",
    description="REST API for checking github repositories.",
    version="1.0.0"
)

# Enable CORS (Allows your frontend/browser to talk to this API)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 2. GLOBAL INSTANCE 
# We instantiate the agent ONCE at startup to load the LLM & Graph efficiently
orchestrator_instance = None

@app.on_event("startup")
def startup_event():
    global orchestrator_instance
    print("Initializing DevOps Orchestrator...")
    try:
        orchestrator_instance = DevOpsOrchestrator()
        print("Orchestrator Ready.")
    except Exception as e:
        print(f"Failed to initialize Agent: {e}")

# 3. DATA MODELS (Pydantic) 

class AnalyzeRequest(BaseModel):
    query: str = Field(
        ..., 
        description="Natural language query for the agent",
        example="Check system status and analyze adenhq/hive"
    )

class AnalyzeResponse(BaseModel):
    report: str = Field(..., description="The Markdown formatted final report")
    # You could also add 'raw_data' here if you modified the agent to return it

# 4. ENDPOINTS 

@app.get("/")
def health_check():
    """Simple health check to verify the server is running."""
    return {"status": "running", "service": "DevOps Agent API"}

@app.post("/api/analyze", response_model=AnalyzeResponse)
async def run_analysis(request: AnalyzeRequest):
    """
    Triggers the DevOps Agent to analyze a repository.
    """
    if not orchestrator_instance:
        raise HTTPException(status_code=500, detail="Agent not initialized")

    print(f"API Request: {request.query}")
    
    try:
        # Run the Class-Based Orchestrator
        result = orchestrator_instance.run(request.query)
        
        # Extract the final answer
        final_markdown = result.get("final_answer", "No response generated.")
        
        return {"report": final_markdown}

    except Exception as e:
        print(f"API Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

