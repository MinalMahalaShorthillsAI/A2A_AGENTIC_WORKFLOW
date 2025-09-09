import random
from datetime import datetime
from logger_config import logger

# ============== TOOL CALL COUNTER ==============

_tool_call_counter = 0

def _increment_tool_counter():
    """Increment the tool call counter for tracking"""
    global _tool_call_counter
    _tool_call_counter += 1

def get_tool_call_counter():
    """Get current tool call count"""
    return _tool_call_counter

def reset_tool_call_counter():
    """Reset tool call counter"""
    global _tool_call_counter
    _tool_call_counter = 0

# ============== CAMERA SYSTEM REMEDIATION FUNCTIONS ==============

def restart_camera_system(camera_id: str, camera_model: str = "Camera"):
    """
    Restarts camera system to resolve imaging and performance issues.
    """
    _increment_tool_counter()
    logger.info(f"MOCK: Restarting camera system for {camera_id}")
    
    # Simulate restart with different outcomes
    success = random.choice([True, True, True, False])  # 75% success rate
    
    if success:
        return {
            "status": "camera_system_restarted",
            "camera_id": camera_id,
            "camera_model": camera_model,
            "timestamp": datetime.now().isoformat(),
            "action": "Camera System Restart",
            "message": f"Camera {camera_id} system restarted successfully. Image processor cleared, autofocus reset.",
            "result": "SUCCESS",
            "estimated_downtime": "45 seconds",
            "systems_reset": ["image_processor", "autofocus", "exposure_control"]
        }
    else:
        return {
            "status": "camera_restart_failed",
            "camera_id": camera_id,
            "camera_model": camera_model,
            "timestamp": datetime.now().isoformat(),
            "action": "Camera System Restart",
            "message": f"Camera {camera_id} restart failed. Lens mechanism may be stuck.",
            "result": "FAILURE",
            "error_code": "CAM_RESTART_BLOCKED"
        }

def adjust_camera_brightness(camera_id: str, brightness_level: str, auto_adjust: bool = True):
    """
    Adjusts camera brightness and exposure settings for optimal imaging.
    """
    _increment_tool_counter()
    logger.info(f"MOCK: Adjusting camera brightness to {brightness_level} for {camera_id}")
    
    # Convert brightness level to technical values
    brightness_mapping = {
        "low": {"iso": 100, "exposure": "1/60", "aperture": "f/8"},
        "medium": {"iso": 400, "exposure": "1/30", "aperture": "f/5.6"},
        "high": {"iso": 800, "exposure": "1/15", "aperture": "f/4"},
        "auto": {"iso": "auto", "exposure": "auto", "aperture": "auto"}
    }
    
    settings = brightness_mapping.get(brightness_level.lower(), brightness_mapping["medium"])
    
    return {
        "status": "camera_brightness_adjusted",
        "camera_id": camera_id,
        "brightness_level": brightness_level,
        "iso_setting": settings["iso"],
        "exposure_time": settings["exposure"],
        "aperture": settings["aperture"],
        "auto_adjust_enabled": auto_adjust,
        "timestamp": datetime.now().isoformat(),
        "action": "Brightness Adjustment",
        "message": f"Camera {camera_id} brightness adjusted to {brightness_level} level with optimized exposure settings",
        "result": "SUCCESS"
    }

def adjust_camera_focus(camera_id: str, focus_mode: str = "auto", focus_distance: str = "infinity"):
    """
    Adjusts camera focus settings to improve image sharpness and clarity.
    """
    _increment_tool_counter()
    logger.info(f"MOCK: Adjusting camera focus mode to {focus_mode} for {camera_id}")
    
    # Simulate focus accuracy based on mode
    accuracy_mapping = {
        "auto": random.choice(["excellent", "good", "fair"]),
        "manual": random.choice(["excellent", "good"]),
        "macro": "excellent",
        "infinity": "good"
    }
    
    result = {
        "accuracy": accuracy_mapping.get(focus_mode, "good"),
        "focus_distance": focus_distance,
        "focus_time": f"{random.randint(1, 3)} seconds"
    }
    
    return {
        "status": "camera_focus_adjusted",
        "camera_id": camera_id,
        "focus_mode": focus_mode,
        "focus_distance": focus_distance,
        "focus_accuracy": result["accuracy"],
        "focus_time": result["focus_time"],
        "timestamp": datetime.now().isoformat(),
        "action": "Focus Adjustment",
        "message": f"Camera {camera_id} focus adjusted to {focus_mode} mode with {result['accuracy']} accuracy",
        "result": "SUCCESS"
    }

def correct_camera_data(camera_id: str, field_name: str, correct_value: str):
    """
    Corrects camera data entry errors in the database.
    """
    _increment_tool_counter()
    logger.info(f"MOCK: Correcting camera data field {field_name} for {camera_id}")
    
    return {
        "status": "camera_data_corrected",
        "camera_id": camera_id,
        "field_corrected": field_name,
        "new_value": correct_value,
        "timestamp": datetime.now().isoformat(),
        "action": "Data Correction",
        "message": f"Camera {camera_id} data field '{field_name}' corrected to '{correct_value}'",
        "result": "SUCCESS"
    }

def validate_camera_specifications(camera_id: str):
    """
    Validates camera specifications against manufacturer database.
    """
    _increment_tool_counter()
    logger.info(f"MOCK: Validating camera specifications for {camera_id}")
    
    # Simulate validation results
    validation_success = random.choice([True, True, False])  # 66% success rate
    
    if validation_success:
        return {
            "status": "camera_specs_validated",
            "camera_id": camera_id,
            "validation_result": "PASSED",
            "timestamp": datetime.now().isoformat(),
            "action": "Specification Validation",
            "message": f"Camera {camera_id} specifications validated successfully against manufacturer database",
            "result": "SUCCESS",
            "fields_validated": ["resolution", "weight", "dimensions", "focus_range"]
        }
    else:
        return {
            "status": "camera_specs_validation_failed",
            "camera_id": camera_id,
            "validation_result": "FAILED",
            "timestamp": datetime.now().isoformat(),
            "action": "Specification Validation",
            "message": f"Camera {camera_id} specifications validation failed - inconsistencies found",
            "result": "FAILURE",
            "error_fields": ["weight", "dimensions"]
        }

# ============== TOOLS LIST ==============

remediation_tools = [
    restart_camera_system,
    adjust_camera_brightness,
    adjust_camera_focus,
    correct_camera_data,
    validate_camera_specifications
]
