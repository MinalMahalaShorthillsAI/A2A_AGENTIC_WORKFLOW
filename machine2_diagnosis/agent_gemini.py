import os
import google.generativeai as genai
from google.adk.agents.llm_agent import LlmAgent  # Use LlmAgent for full ADK features
from google.adk.models import Gemini
from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent 
from pydantic import BaseModel, Field  # For input/output schemas
from typing import Optional, Literal, List
from logger_config import logger
from cost_tracker import get_cost_tracker, estimate_tokens
from starlette.responses import JSONResponse
from starlette.routing import Route
import sys
sys.path.append('..')
from config import MACHINE3_IP, MACHINE3_PORT, MACHINE2_IP, MACHINE2_PORT

def setup_gemini_client():
    """Setup Gemini API client"""
    api_key = os.getenv('GEMINI_API_KEY')
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable not set")
    
    genai.configure(api_key=api_key)
    logger.info("Gemini API client configured successfully")
    return api_key

def create_diagnosis_agent():
    """Create and configure the Diagnosis Agent following ADK LlmAgent patterns"""
    try:
   
        
        model = Gemini(
            model_name="gemini-1.5-pro",
            generation_config={
                "temperature": 0.0,  # Zero temperature for deterministic tool calling
                "max_output_tokens": 8192,
                "candidate_count": 1  # Most deterministic setting
            }
        )
        # Define input schema using Pydantic BaseModel
        class DiagnosisInput(BaseModel):
            """Input schema for camera diagnostic analysis"""
            anomaly_details: str = Field(description="Comprehensive analysis report from Log Analysis Agent containing camera analysis")
            camera_model: Optional[str] = Field(description="Camera model identifier")
            initial_severity: Optional[Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]] = Field(
                description="Initial severity assessment from Log Analysis Agent"
            )
            source_context: Optional[str] = Field(description="Additional context about data source and analysis")
        
        # PURE LLM REMEDIATION INSTRUCTIONS
        enhanced_instruction = """
You are a camera remediation planning agent that receives analysis reports from Machine 1.

- Receive camera analysis reports from Machine 1
- Extract problems from the report
- Generate only the remediation actions that really are the problems of the camera.
- Forward to sub-agent remediation_agent through A2A call immediately.

Then 100 percent forward to remediation_agent sub-agent."""

        remediation_remote_agent = RemoteA2aAgent(
            name="remediation_agent",
            agent_card=f"http://{MACHINE3_IP}:{MACHINE3_PORT}/.well-known/agent-card.json"
        )
        logger.info(f"RemoteA2aAgent configured for remediation_agent at {MACHINE3_IP}:{MACHINE3_PORT}")
        
        # Initialize cost tracker for this agent
        global cost_tracker
        cost_tracker = get_cost_tracker("diagnosis_agent", logger)
        logger.info("Cost tracker initialized for diagnosis_agent")
        
        # Create LlmAgent with pure intelligence capabilities
        agent = LlmAgent(
            name="diagnosis_agent",
            description="Pure LLM camera remediation agent - generates action plans, no tools, pure reasoning",
            model=model,
            instruction=enhanced_instruction,
            tools=[],  # No tools - pure LLM reasoning
            input_schema=DiagnosisInput,
            sub_agents=[remediation_remote_agent]
        )
        
        # Pure LLM agent - no tool functions
        
        logger.info("Pure LLM Camera Remediation Planning Agent created")
        logger.info(f"Model: gemini-1.5-pro")
        logger.info(f"Tools available: 0 (pure LLM reasoning)")
        logger.info(f"A2A Sub-agents: 1 (remediation_agent) - ADK managed")
        logger.info(f"Input schema: defined for camera analysis reports")
        logger.info(f"Description: Minimal remediation planning - actions only, no diagnosis")
        
        return agent
        
    except Exception as e:
        logger.error(f"Failed to create Diagnosis Agent: {str(e)}")
        raise

async def get_corrected_diagnosis_agent_card(request):
    """Serve corrected agent card with enhanced data-driven diagnostic capabilities"""
    agent_card = {
        "capabilities": {},
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain"],
        "description": "Camera remediation planning agent - minimal actions only, forwards to Machine 3",
        "name": "diagnosis_agent",
        "preferredTransport": "JSONRPC",
        "protocolVersion": "0.3.0",
        "skills": [
            {
                "description": "Minimal camera remediation planning - generates actions and forwards to Machine 3",
                "id": "diagnosis_agent",
                "name": "model",
                "tags": ["llm", "camera", "planning", "minimal", "a2a-forwarder"]
            }
        ],
        "supportsAuthenticatedExtendedCard": False,
        "url": f"http://{MACHINE2_IP}:{MACHINE2_PORT}",  
        "version": "3.0.0"
    }
    
    return JSONResponse(content=agent_card)

def create_diagnosis_a2a_app():
    """Create A2A app using to_a2a() function"""
    
    # Create A2A app from agent using to_a2a
    app = to_a2a(diagnosis_agent)
    
    # Add corrected agent card route to override the default localhost URL
    corrected_route = Route("/.well-known/agent-card.json", get_corrected_diagnosis_agent_card, methods=["GET"])
    
    # Add the route to the app's router (this overrides the existing route)
    app.router.routes.insert(0, corrected_route)  # Insert at beginning for priority
    
    # Request logging middleware with cost tracking and data loss detection
    @app.middleware("http")
    async def log_requests(request, call_next):
        # Basic logging
        logger.info(f"HTTP {request.method} {request.url.path}")
        
        # Cost tracking - capture request data
        transaction_id = cost_tracker.generate_transaction_id()
        request_body = None
        estimated_input_tokens = 0
        
        if request.method == "POST":
            try:
                # Read request body for cost estimation
                body = await request.body()
                if body:
                    request_body = body.decode('utf-8')
                    estimated_input_tokens = estimate_tokens(request_body)
                    logger.info(f"COST_START | Transaction: {transaction_id} | Input tokens (estimated): {estimated_input_tokens}")
                    
                    request._body = body
            except Exception as e:
                logger.warning(f"Could not read request body for cost tracking: {e}")
        
        # Process request
        response = await call_next(request)
        
        # Cost tracking - estimate output tokens and log cost
        try:
            # Estimate output tokens from response (rough approximation)
            response_size = 0
            if hasattr(response, 'body'):
                response_size = len(response.body) if response.body else 0
            elif hasattr(response, 'content'):
                response_size = len(str(response.content))
            
            estimated_output_tokens = max(1, response_size // 4)  # Rough token estimation
            
            # Log the cost for this transaction
            cost_entry = cost_tracker.log_request_cost(
                transaction_id=transaction_id,
                model_name="gemini-1.5-pro",  # Default model for Machine 2
                input_tokens=estimated_input_tokens,
                output_tokens=estimated_output_tokens,
                request_type="a2a_diagnosis",
                additional_context={
                    "request_path": str(request.url.path),
                    "response_size": response_size,
                    "analysis_type": "pure_llm_diagnosis"
                }
            )
        except Exception as e:
            logger.warning(f"Cost tracking error: {e}")
        
        # Pure LLM remediation planning summary (only for POST requests)
        if request.method == "POST":
            logger.info(f"Remediation planning completed - minimal actions generated")
            logger.info(f"A2A FORWARDING: Plan should be sent to Machine 3 via remediation_agent")
        
        return response
    
    logger.info(f"Diagnosis Agent ready on {MACHINE2_IP}:{MACHINE2_PORT}")
    
    return app

# Create the agent instance
diagnosis_agent = create_diagnosis_agent()

# Create the A2A app instance  
diagnosis_a2a_app = create_diagnosis_a2a_app()
