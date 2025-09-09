import os
import csv
import json
import google.generativeai as genai
from google.adk.agents.llm_agent import LlmAgent
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent
from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.models import Gemini
from google.adk.runners import InMemoryRunner
from google.genai import types
from pydantic import BaseModel, Field
from dataset_loader import load_benchmark_datasets, format_benchmark_for_llm
from logger_config import logger
from cost_tracker import get_cost_tracker, estimate_tokens
from starlette.responses import JSONResponse
from starlette.routing import Route
from fastapi import Request
from fastapi.responses import StreamingResponse
import asyncio
import sys
sys.path.append('..')
from config import MACHINE1_IP, MACHINE1_PORT, MACHINE2_IP, MACHINE2_PORT, MACHINE3_IP, MACHINE3_PORT

# Global variables
agent_runner = None

def setup_gemini_client():
    """Setup Gemini API client"""
    api_key = os.getenv('GEMINI_API_KEY')
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable not set")
    
    genai.configure(api_key=api_key)
    logger.info("Gemini API client configured successfully")
    return api_key

def create_log_analysis_agent():
    """Create and configure the Log Analysis Agent following ADK LlmAgent patterns"""
    try:
        # Setup Gemini client
        api_key = setup_gemini_client()
        
        # Use working Flash model (cameras work perfectly with it)
        model = Gemini(
            generation_config={
                "temperature": 0.1,
                "max_output_tokens": 8192,
                "candidate_count": 1
            }
        )
        logger.info("Gemini model configured with working Flash model (cameras work perfectly)")
        
        # Define input schema: single record analysis
        class RecordAnalysisInput(BaseModel):
            """Input schema: a single CSV record to analyze for anomalies."""
            record: dict = Field(description="A single CSV record as a dictionary")
        
        # Store the agent runner globally
        global agent_runner

        enhanced_instruction = """You are an expert camera analyst with access to a comprehensive benchmark dataset of NORMAL cameras. Analyze individual camera records by comparing them against this benchmark where you will find the model of the currect log record.

        MISSION: Compare each incoming camera record against the benchmark dataset (normal cameras) to identify quality issues, anomalies, and potential problems, and assume that the benchmark dataset is the correct one with no problems.
        You have to carefully analyze the record and compare it with the benchmark dataset and identify the anomalies and potential problems.

        WHAT YOU'RE ANALYZING:
        - Single camera records that may be normal OR problematic
        - Each record should be compared against your benchmark knowledge
        - Identify cameras that deviate significantly from normal patterns

        ANALYSIS PROCESS:
        1. Compare camera against benchmark patterns
        2. Identify any significant anomalies or problems  
        3. Determine severity level
        4. If HIGH/CRITICAL, forward to diagnosis_agent

        RESPONSE FORMAT:
        CAMERA: [Model]
        PROBLEMS: [Brief list of issues found, if any]
        SEVERITY: [LOW/MEDIUM/HIGH/CRITICAL]
        
        BENCHMARK COMPARISON:
        [Analyze how this camera compares to the benchmark dataset patterns]
        
        DEVIATION ANALYSIS:
        [Identify how this camera deviates from normal benchmark patterns]
        
        TECHNICAL ASSESSMENT:
        [Evaluate camera capabilities and quality]
        
        VALUE ASSESSMENT:
        [Analyze price, age, and feature relationships]
        
        OVERALL SEVERITY: [LOW/MEDIUM/HIGH/CRITICAL]
        
        RECOMMENDATION:
        [Based on your analysis, recommend if this needs further diagnosis, if you find any ranges that are not normal, you should forward this to sub-agent diagnosis_agent via A2A Call for further analysis]
        
        LOG REFERENCE DATA:
        [All original record fields and values]

        SEVERITY FORWARDING:
        If severity is HIGH/CRITICAL, forward this complete report to sub-agent diagnosis_agent via A2A Call.
        """
        # Create RemoteA2aAgent for diagnosis_agent via ADK A2A infrastructure
        diagnosis_remote_agent = RemoteA2aAgent(
            name="diagnosis_agent",
            agent_card=f"http://{MACHINE2_IP}:{MACHINE2_PORT}/.well-known/agent-card.json"
        )
        logger.info(f"RemoteA2aAgent configured for diagnosis_agent at {MACHINE2_IP}:{MACHINE2_PORT}")
        
        # Create LlmAgent with ADK A2A infrastructure pattern
        # Note: Using sub_agents for ADK-managed A2A communication via prompt triggers
        agent = LlmAgent(
            name="log_analysis_agent",
            description="Expert IoT analysis agent: performs comprehensive device analysis using multiple tools to generate detailed analytical reports. For MEDIUM/HIGH/CRITICAL cases, automatically consults diagnosis_agent sub-agent for specialized expertise and remediation recommendations.",
            model=model,
            instruction=enhanced_instruction,
            tools=[],  # No tools - pure LLM reasoning
            input_schema=RecordAnalysisInput,
            sub_agents=[diagnosis_remote_agent]
        )
        
        logger.info("Log Analysis LlmAgent created following ADK A2A infrastructure patterns")
        logger.info(f"Model: gemini-1.5-pro")
        logger.info("Tool-free architecture: Pure LLM reasoning with benchmark datasets")
        logger.info(f"A2A Sub-agents: 1 (diagnosis_agent) - ADK managed")
        logger.info(f"Input schema: defined for structured requests")
        logger.info(f"Description: {agent.description[:100]}...")
        
        # Create in-memory runner for agent invocation
        runner = InMemoryRunner(
            agent=agent,
            app_name="log_analysis_agent"
        )
        agent_runner = runner
        logger.info("InMemoryRunner created for agent invocation")
        
        # Initialize cost tracker for this agent
        global cost_tracker
        cost_tracker = get_cost_tracker("log_analysis_agent", logger)
        logger.info("Cost tracker initialized for log_analysis_agent")
        
        return agent
        
    except Exception as e:
        logger.error(f"Failed to create Log Analysis Agent: {str(e)}")
        raise

async def get_corrected_log_agent_card(request):
    """Serve corrected agent card for camera analysis with tool-free architecture"""
    agent_card = {
        "capabilities": {},
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain"],
        "description": "Pure LLM camera analysis agent with benchmark dataset intelligence - no tools, pure reasoning",
        "name": "camera_analysis_agent",
        "preferredTransport": "JSONRPC",
        "protocolVersion": "0.3.0",
        "skills": [
            {
                "description": "Pure LLM camera analysis with benchmark dataset comparison",
                "id": "camera_analysis_agent",
                "name": "model",
                "tags": ["llm", "camera", "benchmark", "pure-reasoning", "tool-free"]
            }
        ],
        "supportsAuthenticatedExtendedCard": False,
        "url": f"http://{MACHINE1_IP}:{MACHINE1_PORT}",
        "version": "3.0.0"
    }
    
    return JSONResponse(content=agent_card)

async def stream_camera_csv_endpoint(request: Request):
    """Stream camera CSV records to the agent for pure LLM analysis with benchmark comparison"""
    try:
        data = await request.json()
        csv_path = data.get("csv_path")

        if not csv_path:
            return JSONResponse({"error": "csv_path is required for camera dataset"}, status_code=400)

        logger.info(f"Starting camera analysis of: {csv_path}")
        logger.info("Using tool-free architecture with benchmark dataset comparison")

        severity_counts = {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}

        async def camera_row_generator():
            row_count = 0
            yield '{"status": "streaming", "results": ['  # JSON array start
            first = True
            
            # Determine dataset type
            current_is_anomaly = "anomaly" in csv_path.lower()
            current_dataset_type = "ANOMALY" if current_is_anomaly else "NORMAL/UNKNOWN"

            # Load benchmark data once for all analysis
            benchmark_data = load_benchmark_datasets()
            benchmark_context = format_benchmark_for_llm(benchmark_data)
            logger.info("Benchmark datasets loaded for camera analysis")

            # Open single camera file
            try:
                with open(csv_path, newline='') as f:
                    reader = csv.DictReader(f)
                    
                    for row in reader:
                        row_count += 1
                        camera_model = row.get('Model', 'unknown')
                        logger.info(f"Processing camera {row_count}: {camera_model}")
                        
                        # LOG CAMERA INPUT DATA
                        logger.info(f"Camera analysis for: {camera_model} ({current_dataset_type})")
                        logger.info(f"Source file: {csv_path}")
                        logger.info(f"Record number: {row_count}")
                        logger.info(f"Camera data ({len(row)} fields)")
                        for key, value in row.items():
                            logger.info(f"   {key}: {value}")
                        logger.info(f"{'='*60}")

                        try:
                            # Create session for each camera
                            session = await agent_runner.session_service.create_session(
                                app_name="log_analysis_agent", user_id="camera_user"
                            )

                            # Prepare enhanced LLM input with benchmark context
                            analysis_context = "ANOMALY RECORD" if current_is_anomaly else "UNKNOWN RECORD"
                            llm_input = f"""{analysis_context} TO ANALYZE:
{json.dumps(row, indent=2)}

COMPLETE BENCHMARK DATASET (NORMAL CAMERAS):
{benchmark_context}

ANALYSIS INSTRUCTIONS:
Study the benchmark dataset above and compare this single camera record against it. The benchmark contains normal/good cameras. Determine if this camera record is normal or problematic by identifying deviations from the benchmark patterns."""

                            content = types.Content(
                                parts=[types.Part.from_text(text=llm_input)],
                                role="user"
                            )
                            
                            # COST TRACKING - Start transaction
                            transaction_id = cost_tracker.generate_transaction_id()
                            estimated_input_tokens = estimate_tokens(llm_input)
                            
                            # LOG LLM INPUT
                            logger.info(f"Pure LLM analysis for camera: {camera_model}")
                            logger.info(f"Input tokens (estimated): {estimated_input_tokens}")
                            logger.info(f"Sending to pure LLM agent (no tools)")
                            logger.info(f"{'─'*60}")

                            # Collect pure LLM response
                            response_text = ""
                            
                            async for event in agent_runner.run_async(
                                user_id=session.user_id, session_id=session.id, new_message=content
                            ):
                                if hasattr(event, 'content') and event.content and hasattr(event.content, 'parts'):
                                    for part in event.content.parts:
                                        if hasattr(part, 'text') and part.text:
                                            response_text += part.text

                            # Log the complete camera analysis
                            logger.info(f"Complete camera analysis for: {camera_model}")
                            logger.info(f"{'='*60}")
                            if response_text and response_text.strip():
                                logger.info(f"{response_text}")
                            else:
                                logger.error(f"Empty response for camera {camera_model}!")
                            logger.info(f"{'='*60}")
                            
                            # COST TRACKING - Calculate and log cost
                            estimated_output_tokens = estimate_tokens(response_text or "")
                            cost_entry = cost_tracker.log_request_cost(
                                transaction_id=transaction_id,
                                model_name="gemini-1.5-flash",
                                input_tokens=estimated_input_tokens,
                                output_tokens=estimated_output_tokens,
                                request_type="camera_analysis",
                                additional_context={
                                    "camera_model": camera_model,
                                    "response_length": len(response_text or ""),
                                    "source_file": csv_path
                                }
                            )

                            # Enhanced severity parsing for camera analysis
                            severity = None
                            if response_text and response_text.strip():
                                text_upper = response_text.upper()
                                # Look for severity indicators
                                if 'OVERALL SEVERITY:' in text_upper:
                                    if 'CRITICAL' in text_upper:
                                        severity = 'CRITICAL'
                                    elif 'HIGH' in text_upper:
                                        severity = 'HIGH'
                                    elif 'MEDIUM' in text_upper:
                                        severity = 'MEDIUM'
                                    elif 'LOW' in text_upper:
                                        severity = 'LOW'
                                # Fallback pattern search
                                elif 'CRITICAL' in text_upper:
                                    severity = 'CRITICAL'
                                elif 'HIGH' in text_upper:
                                    severity = 'HIGH'
                                elif 'MEDIUM' in text_upper:
                                    severity = 'MEDIUM'
                                else:
                                    severity = 'LOW'
                            
                            logger.info(f"Camera severity assessment: {camera_model} -> {severity}")

                            # A2A forwarding for problematic cameras
                            if severity in ['MEDIUM', 'HIGH', 'CRITICAL']:
                                logger.info(f"A2A forwarding required: {camera_model} ({severity} severity)")
                                logger.info(f"Camera report will be sent to diagnosis_agent for further analysis")
                            
                            if severity in severity_counts:
                                severity_counts[severity] += 1

                            # Yield camera result
                            if not first:
                                yield ","
                            first = False
                            yield json.dumps({
                                "row": row_count,
                                "camera_model": camera_model,
                                "response": response_text,
                                "severity": severity,
                                "analysis_type": "pure_llm_with_benchmark",
                                "dataset_type": current_dataset_type
                            })

                            await asyncio.sleep(0)

                        except Exception as e:
                            logger.error(f"Error processing camera {row_count}: {str(e)}")
                            if not first:
                                yield ","
                            first = False
                            yield json.dumps({
                                "row": row_count,
                                "camera_model": camera_model,
                                "error": str(e)
                            })
                
            except Exception as file_error:
                logger.error(f"Error reading camera file: {file_error}")
                yield json.dumps({"error": f"File processing error: {str(file_error)}"})
            
            # Log session cost summary
            cost_tracker.log_session_summary()
            session_summary = cost_tracker.get_session_summary()
            
            # Send camera analysis summary
            yield f'], "severity_counts": {json.dumps(severity_counts)}, "cost_summary": {json.dumps(session_summary)}, "total_cameras": {row_count}, "status": "completed"}}'

        return StreamingResponse(camera_row_generator(), media_type="application/json")

    except Exception as e:
        logger.error(f"Error in camera streaming endpoint: {str(e)}")
        return JSONResponse({"error": str(e)}, status_code=500)

async def stream_csv_redirect(request: Request):
    """Redirect old IoT endpoint to new camera endpoint with format conversion"""
    logger.info("Redirecting /stream_csv to camera-only analysis")
    
    try:
        data = await request.json()
        csv_paths = data.get("csv_paths", [])
        csv_path = data.get("csv_path")
        
        # Convert old multi-file format to single camera file
        camera_file = None
        if csv_paths:
            # Look for camera dataset in the list
            for path in csv_paths:
                if "camera" in str(path).lower():
                    camera_file = path
                    break
            # If no camera file found, use first file
            if not camera_file and csv_paths:
                camera_file = csv_paths[0]
        elif csv_path:
            camera_file = csv_path
        
        if not camera_file:
            return JSONResponse({"error": "No camera dataset found in request"}, status_code=400)
        
        logger.info(f"Converting multi-file request to camera-only: {camera_file}")
        
        # Create new request with single camera file
        camera_request_data = {"csv_path": camera_file}
        
        # Create a new mock request object
        from starlette.requests import Request
        import io
        
        scope = request.scope.copy()
        
        # Create camera-only request
        camera_data = json.dumps(camera_request_data).encode()
        receive = lambda: {"type": "http.request", "body": camera_data, "more_body": False}
        
        # Create new request object for camera endpoint
        class MockRequest:
            def __init__(self, data):
                self.data = data
                
            async def json(self):
                return self.data
        
        mock_request = MockRequest(camera_request_data)
        return await stream_camera_csv_endpoint(mock_request)
        
    except Exception as e:
        logger.error(f"Error in redirect conversion: {e}")
        return JSONResponse({"error": f"Redirect conversion failed: {str(e)}"}, status_code=500)

def create_log_analysis_a2a_app():
    """Create A2A app using to_a2a() function"""
    
    # Create A2A app from agent using to_a2a
    app = to_a2a(log_analysis_agent)
    
    # Add corrected agent card route to override the default localhost URL
    corrected_route = Route("/.well-known/agent-card.json", get_corrected_log_agent_card, methods=["GET"])
    
    # Add camera streaming endpoint
    camera_streaming_route = Route("/stream_camera_csv", stream_camera_csv_endpoint, methods=["POST"])
    
    # Add backward compatibility redirect for old IoT endpoint
    legacy_streaming_route = Route("/stream_csv", stream_csv_redirect, methods=["POST"])
    
    # Add the routes to the app's router
    app.router.routes.insert(0, corrected_route)  # Insert at beginning for priority
    app.router.routes.append(camera_streaming_route)     # Add camera endpoint
    app.router.routes.append(legacy_streaming_route)     # Add legacy redirect
    
    logger.info("A2A App created for Log Analysis Agent using to_a2a()")
    logger.info(f"Agent: {log_analysis_agent.name}")
    logger.info(f"Port: {MACHINE1_PORT}")
    logger.info(f"Agent card URL fixed to: http://{MACHINE1_IP}:{MACHINE1_PORT}")
    logger.info(f"Camera streaming endpoint: http://{MACHINE1_IP}:{MACHINE1_PORT}/stream_camera_csv")
    logger.info(f"Legacy redirect endpoint: http://{MACHINE1_IP}:{MACHINE1_PORT}/stream_csv -> camera")
    logger.info("Tool-free architecture: Pure LLM reasoning with benchmark datasets")
    
    return app

# Create the agent instance
log_analysis_agent = create_log_analysis_agent()

# Create the A2A app instance  
log_analysis_a2a_app = create_log_analysis_a2a_app()
