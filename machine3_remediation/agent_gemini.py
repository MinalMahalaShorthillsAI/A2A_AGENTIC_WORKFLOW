import os
import google.generativeai as genai
from google.adk.agents.llm_agent import LlmAgent
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent
from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.models import Gemini
from pydantic import BaseModel, Field
from typing import Optional, Literal
from tools import remediation_tools, get_tool_call_counter, reset_tool_call_counter
from logger_config import logger
from starlette.responses import JSONResponse
from starlette.routing import Route
import sys
sys.path.append('..')
from config import MACHINE1_IP, MACHINE1_PORT, MACHINE3_IP, MACHINE3_PORT
from cost_tracker import get_cost_tracker, estimate_tokens

def setup_gemini_client():
    """Setup Gemini API client"""
    api_key = os.getenv('GEMINI_API_KEY')
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable not set")
    
    genai.configure(api_key=api_key)
    logger.info("Gemini API client configured successfully")
    return api_key

def create_remediation_agent():
    """Create and configure the Camera Remediation Agent with tools"""
    try:
        api_key = setup_gemini_client()
        
        model = Gemini(model_name="gemini-1.5-pro")
        logger.info("Gemini model created: gemini-1.5-pro")
        
        class RemediationInput(BaseModel):
            """Input schema for camera remediation implementation"""
            remediation_plan: str = Field(description="Remediation actions from Machine 2")
            camera_model: Optional[str] = Field(description="Camera model identifier")
            severity: Optional[Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]] = Field(
                description="Severity level from previous analysis"
            )
        
        enhanced_instruction = """You are a camera remediation implementation agent that receives remediation plans from Machine 2.

1. Read remediation plan from Machine 2
2. Call appropriate tools based on problems identified (Compulsory)
3. **Execute tools to implement fixes, atleast one tool should be executed.**
4. Return consolidated SUCCESS report
5. If the resolution cannot be done through the tools, return PARTIAL/FAILURE report, including the reason for the failure.

RESPONSE FORMAT:
REMEDIATION RESULTS: [SUCCESS/PARTIAL/FAILURE]
ACTIONS TAKEN:
✅ [Tool 1]: [Result] 
✅ [Tool 2]: [Result]
✅ [Tool 3]: [Result]

FINAL STATUS: [SUCCESS/PARTIAL/FAILURE]

send the report to the sub-agent log_analysis_agent via A2A call."""
        
        log_analysis_agent = RemoteA2aAgent(
            name="log_analysis_agent",
            agent_card=f"http://{MACHINE1_IP}:{MACHINE1_PORT}/.well-known/agent-card.json"
        )
        logger.info(f"RemoteA2aAgent configured for log_analysis_agent at {MACHINE1_IP}:{MACHINE1_PORT}")
        
        # Initialize cost tracker for this agent
        global cost_tracker
        cost_tracker = get_cost_tracker("remediation_agent", logger)
        logger.info("Cost tracker initialized for remediation_agent")
        
        agent = LlmAgent(
            name="remediation_agent",
            description="Camera remediation implementation agent with specialized tools for camera fixes",
            model=model,
            instruction=enhanced_instruction,
            tools=remediation_tools,  # Camera remediation tools
            input_schema=RemediationInput,
            sub_agents=[log_analysis_agent]
        )
        
        logger.info("Camera Remediation Implementation Agent with Tools created")
        logger.info(f"Model: gemini-1.5-pro")
        logger.info(f"Tools available: {len(remediation_tools)} (camera remediation)")
        logger.info(f"Tool names: {[tool.__name__ for tool in remediation_tools]}")
        logger.info(f"A2A Sub-agents: 1 (log_analysis_agent) - ADK managed")
        logger.info(f"Input schema: defined for camera remediation requests")
        logger.info(f"Description: Camera remediation implementation with tools")
        
        return agent
        
    except Exception as e:
        logger.error(f"Failed to create Camera Remediation Agent: {str(e)}")
        raise

async def get_corrected_remediation_agent_card(request):
    """Serve corrected agent card for camera remediation agent"""
    agent_card = {
        "capabilities": {},
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain"],
        "description": "Camera remediation implementation agent with specialized tools for camera fixes",
        "name": "remediation_agent",
        "preferredTransport": "JSONRPC",
        "protocolVersion": "0.3.0",
        "skills": [
            {
                "description": "Camera remediation implementation with specialized repair tools",
                "id": "remediation_agent",
                "name": "model",
                "tags": ["llm", "camera", "remediation", "tools", "implementation"]
            },
            {
                "description": "Restarts camera systems to resolve imaging and performance issues",
                "id": "remediation_agent-restart_camera_system",
                "name": "restart_camera_system",
                "tags": ["llm", "tools", "camera", "restart", "imaging"]
            },
            {
                "description": "Adjusts camera brightness and exposure settings for optimal image quality",
                "id": "remediation_agent-adjust_camera_brightness",
                "name": "adjust_camera_brightness",
                "tags": ["llm", "tools", "camera", "brightness", "exposure"]
            },
            {
                "description": "Adjusts camera focus settings to improve image sharpness and clarity",
                "id": "remediation_agent-adjust_camera_focus",
                "name": "adjust_camera_focus",
                "tags": ["llm", "tools", "camera", "focus", "sharpness"]
            },
            {
                "description": "Corrects camera data entry errors in the database",
                "id": "remediation_agent-correct_camera_data",
                "name": "correct_camera_data",
                "tags": ["llm", "tools", "camera", "data", "correction"]
            },
            {
                "description": "Validates camera specifications against manufacturer database",
                "id": "remediation_agent-validate_camera_specifications",
                "name": "validate_camera_specifications",
                "tags": ["llm", "tools", "camera", "validation", "specs"]
            }
        ],
        "supportsAuthenticatedExtendedCard": False,
        "url": f"http://{MACHINE3_IP}:{MACHINE3_PORT}",
        "version": "3.0.0"
    }
    
    return JSONResponse(content=agent_card)

def create_remediation_a2a_app():
    """Create A2A app for camera remediation agent"""
    
    app = to_a2a(remediation_agent)
    
    corrected_route = Route("/.well-known/agent-card.json", get_corrected_remediation_agent_card, methods=["GET"])
    
    app.router.routes.insert(0, corrected_route)
    
    # Request logging middleware with cost tracking and remediation flow monitoring
    @app.middleware("http")
    async def log_requests(request, call_next):
        # Basic logging
        logger.info(f"HTTP {request.method} {request.url.path}")
        
        # Reset counter before request
        reset_tool_call_counter()
        
        # Cost tracking - capture request data
        transaction_id = cost_tracker.generate_transaction_id()
        request_body = None
        estimated_input_tokens = 0
        tool_count = 0  # Initialize for cost tracking
        
        if request.method == "POST":
            try:
                # Read request body for cost estimation
                body = await request.body()
                if body:
                    request_body = body.decode('utf-8')
                    estimated_input_tokens = estimate_tokens(request_body)
                    logger.info(f"COST_START | Transaction: {transaction_id} | Input tokens (estimated): {estimated_input_tokens}")
                    
                    # Recreate request with body for downstream processing
                    from starlette.requests import Request as StarletteRequest
                    import io
                    request._body = body
            except Exception as e:
                logger.warning(f"Could not read request body for cost tracking: {e}")
        
        # Process request
        response = await call_next(request)
        
        # Check tool execution and remediation flow
        tool_count = get_tool_call_counter()
        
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
                model_name="gemini-1.5-pro",  # Default model for Machine 3
                input_tokens=estimated_input_tokens,
                output_tokens=estimated_output_tokens,
                request_type="a2a_remediation",
                additional_context={
                    "tool_calls": tool_count,
                    "request_path": str(request.url.path),
                    "response_size": response_size,
                    "remediation_functions_called": tool_count
                }
            )
        except Exception as e:
            logger.warning(f"Cost tracking error: {e}")
        
        # Remediation execution flow monitoring (only for POST requests)
        if request.method == "POST":
            if tool_count >= 1:
                logger.info(f"Remediation tools executed: {tool_count}")
                logger.info(f"REMEDIATION CONFIRMATION: Should be sent back to Machine 1")
                logger.info(f"CAMERA_REMEDIATION_FLOW: Review logs above for camera-specific remediation actions")
                logger.info(f"A2A_FLOW_STATUS: Remediation -> Machine 1 (completing circular flow)")
            elif tool_count == 0:
                logger.warning(f"No remediation tools called - check LLM instructions and remediation plan input")
        
        return response
    
    logger.info("A2A App created for Camera Remediation Agent using to_a2a()")
    logger.info(f"Agent: {remediation_agent.name}")
    logger.info(f"Port: {MACHINE3_PORT}")
    logger.info(f"Agent card URL: http://{MACHINE3_IP}:{MACHINE3_PORT}")
    logger.info(f"Cost tracking middleware enabled for all requests")
    logger.info(f"Camera remediation tool monitoring enabled")
    
    return app

remediation_agent = create_remediation_agent()

remediation_a2a_app = create_remediation_a2a_app()
