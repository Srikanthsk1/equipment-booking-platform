"""Load prompt text used by the booking assistant."""

from importlib.resources import files

import yaml


def load_system_prompt() -> str:
    """Read and validate the system prompt packaged with the agent.

    Returns:
        The system prompt template, including its timezone placeholder.

    Raises:
        RuntimeError: If the YAML file does not contain a non-empty prompt.
    """
    prompt_path = files("equipment_assistant.agent.prompts").joinpath(
        "system_prompt.yaml"
    )
    document = yaml.safe_load(prompt_path.read_text(encoding="utf-8"))
    prompt = document.get("system_prompt") if isinstance(document, dict) else None
    if not isinstance(prompt, str) or not prompt.strip():
        raise RuntimeError("The system prompt YAML must define a non-empty system_prompt.")
    return prompt.strip()
