
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

STRATEGY_PATH = BASE_DIR / "config" / "strategies.json"


def select_strategy(segment):

    # Step 1: Load communication strategies
    with open(STRATEGY_PATH, "r", encoding="utf-8") as file:
        strategies = json.load(file)

    # Step 2: Find the strategy for the given segment
    selected = strategies.get(segment)

    # Step 3: Handle invalid segments
    if selected is None:
        return {
            "status": "NO_STRATEGY",
            "message": "No approved strategy found"
        }

    # Step 4: Return the selected strategy
    return {
        "status": "STRATEGY_SELECTED",
        "segment": segment,
        "strategy": selected["strategy"],
        "tone": selected["tone"],
        "objective": selected["objective"]
    }
