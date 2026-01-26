import json
import re
from typing import Dict, List

# Import configuration
from config import cohere_client, logger
from prompts import PHOTOEDITOR_SYSTEM_PROMPT, GENERAL_HELP_PROMPT

# Utility function to parse simple image editing commands locally
def parse_image_command(text):
    command = text.lower().strip()
    
    # Background commands: support setting color (hex code) if specified
    if "set bg" in command or "set background" in command or "change background" in command:
        colors = {
            "black": "000000",
            "white": "FFFFFF",
            "red": "FF0000",
            "green": "00FF00",
            "blue": "0000FF",
            "yellow": "FFFF00",
            "purple": "800080",
            "pink": "FFC0CB",
            "orange": "FFA500",
            "gray": "808080",
            "transparent": "transparent"
        }
        for color_name, color_code in colors.items():
            if color_name in command:
                return {"action": "set_background", "color": color_code}
        hex_match = re.search(r'#([0-9a-fA-F]{6})', command)
        if hex_match:
            return {"action": "set_background", "color": hex_match.group(1)}
    
    if "padding" in command or "add space" in command:
        padding_match = re.search(r'(\d+(\.\d+)?)', command)
        if padding_match:
            padding = float(padding_match.group(1))
            if padding > 1:
                padding = padding / 100
            return {"action": "set_padding", "padding": str(padding)}
    
    # No command detected
    return {"action": "none"}

# Session-based conversation storage
conversation_store: Dict[str, List[str]] = {}

def interpret_user_request(query: str, session_id: str) -> dict:
    """
    Unify Cohere and local command parsing.
    Updated to support multiple actions in a single request and session-based conversation.
    """
    try:
        # Get conversation history for this session (or empty list if new session)
        session_conversation = conversation_store.get(session_id, [])
        conversation_context = "\n".join([f"User: {msg}" for msg in session_conversation[-3:]])
        
        cohere_resp = cohere_client.chat(
            model="command-a-03-2025",
            messages=[
                {
                    "role": "system",
                    "content": PHOTOEDITOR_SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": f"Conversation history:\n{conversation_context}\n\nUser's current request: {query}\n\nRespond with only the JSON object:"
                }
            ],
            max_tokens=200,
            temperature=0.1
        )
        
        command_text = cohere_resp.message.content[0].text.strip()
        json_match = re.search(r'(\{.*\})', command_text, re.DOTALL)
        if json_match:
            command_text = json_match.group(1)
            
        command_data = json.loads(command_text)
        
        valid_actions = ["set_background", "set_padding", "set_shadow", "set_lighting", 
                         "remove_text", "expand_image", "set_output_size", "toggle_background_remove", "none"]
        
        # Handle both single action and multiple actions format
        if "actions" in command_data:
            # Multiple actions format
            valid_commands = []
            for action_item in command_data["actions"]:
                if action_item.get("action") in valid_actions:
                    valid_commands.append(action_item)
            if valid_commands:
                return {"actions": valid_commands}
            else:
                return {"action": "none"}
        else:
            # Single action format (for backward compatibility)
            if command_data.get("action") not in valid_actions:
                command_data["action"] = "none"
            return command_data
            
    except Exception as e:
        logger.error(f"Error interpreting with Cohere: {str(e)}")
        return {"action": "none"}

    # Fallback to local parsing if necessary
    if (command_data.get("action", "none") == "none" and
        not command_data.get("actions", [])):
        fallback_data = parse_image_command(query)
        if fallback_data.get("action", "none") != "none":
            return fallback_data
    
    return command_data

async def chat_with_cohere(query: str, session_id: str = "default"):
    """Process a user query with the Cohere agent"""
    # Initialize session if it doesn't exist
    if session_id not in conversation_store:
        conversation_store[session_id] = []
    
    # Add query to session history
    conversation_store[session_id].append(query)
    
    # Keep only the most recent messages to prevent memory issues
    if len(conversation_store[session_id]) > 10:
        conversation_store[session_id] = conversation_store[session_id][-10:]
    
    action_data = interpret_user_request(query, session_id)

    # Check if we have multiple actions
    if "actions" in action_data and action_data["actions"]:
        actions_list = action_data["actions"]
        result = "Multiple actions recognized: "
        action_descriptions = []
        
        for action_item in actions_list:
            action = action_item.get("action")
            
            if action == "set_background" and (action_item.get("color") or action_item.get("prompt")):
                if action_item.get("color"):
                    action_descriptions.append(f"Background color to {action_item.get('color')}")
                else:
                    action_descriptions.append(f"Background with prompt: {action_item.get('prompt')}")
            elif action == "set_padding" and action_item.get("padding"):
                action_descriptions.append(f"Padding of {action_item.get('padding')}")
            elif action == "set_shadow" and action_item.get("mode"):
                action_descriptions.append(f"Shadow mode: {action_item.get('mode')}")
            elif action == "set_lighting" and action_item.get("mode"):
                action_descriptions.append(f"Lighting mode: {action_item.get('mode')}")
            elif action == "remove_text" and action_item.get("mode"):
                action_descriptions.append(f"Text removal: {action_item.get('mode')}")
            elif action == "expand_image" and action_item.get("mode"):
                action_descriptions.append(f"Expansion: {action_item.get('mode')}")
            elif action == "set_output_size" and action_item.get("size"):
                action_descriptions.append(f"Output size: {action_item.get('size')}")
            elif action == "toggle_background_remove":
                action_descriptions.append("Background removal")
        
        result += ", ".join(action_descriptions) + "."
        return {"answer": result, "commands": actions_list}
    
    # Handle single action (existing logic)
    if action_data.get("action") == "set_background":
        if not (action_data.get("color") or action_data.get("prompt")):
            return {"answer": "I need a color or a background prompt to set the background.", 
                    "command": {"action": "none"}}
    elif action_data.get("action") == "set_padding" and not action_data.get("padding"):
        return {"answer": "I need a padding value between 0 and 1. Try again with a specific value.", 
                "command": {"action": "none"}}

    if action_data.get("action", "none") != "none":
        result = f"Action recognized: {action_data.get('action')}."
        if action_data.get("action") == "set_background":
            if action_data.get("color"):
                result += f" Setting background color to: {action_data.get('color')}."
            elif action_data.get("prompt"):
                result += f" Setting background with prompt: {action_data.get('prompt')}."
        elif action_data.get("action") == "set_padding":
            result += f" Adding padding of {action_data.get('padding')}."
        elif action_data.get("action") == "set_shadow":
            result += f" Shadow mode: {action_data.get('mode')}."
        elif action_data.get("action") == "set_lighting":
            result += f" Lighting mode: {action_data.get('mode')}."
        elif action_data.get("action") == "remove_text":
            result += f" Text removal mode: {action_data.get('mode')}."
        elif action_data.get("action") == "expand_image":
            result += f" Expansion mode: {action_data.get('mode')}."
        elif action_data.get("action") == "set_output_size":
            result += f" Setting output size to: {action_data.get('size')}."
        elif action_data.get("action") == "toggle_background_remove":
            result += " Toggling background removal."
        
        return {"answer": result, "command": action_data}

    try:
        cohere_resp = cohere_client.chat(
            model="command-a-03-2025",
            messages=[
                {
                    "role": "system",
                    "content": GENERAL_HELP_PROMPT
                },
                {
                    "role": "user",
                    "content": query
                }
            ],
            max_tokens=150,
            temperature=0.2
        )
        text_answer = cohere_resp.message.content[0].text.strip()
    except Exception as e:
        logger.error(f"Error generating response with Cohere: {str(e)}")
        text_answer = f"Error processing request via Cohere: {str(e)}"
    
    return {"answer": text_answer, "command": {"action": "none"}}
