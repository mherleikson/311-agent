"""NYC 311 agent: answers plain-English questions by calling the tools in tools.py."""
import json
from datetime import date

import anthropic

from tools import counts_by, daily_counts, get_weather, percent_change  # 1. IMPORT

MODEL = "claude-haiku-5-5"
MAX_STEPS = 8

client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from your Terminal

# 2. DESCRIBE each tool. This is all the model knows about them.
TOOLS = [
    {
        "name": "counts_by",
        "description": (
            "Count NYC 311 requests grouped by one column, highest first. "
            "Use for questions about top complaints, agencies, or boroughs."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "column": {
                    "type": "string",
                    "enum": ["borough", "agency", "complaint_type"],
                },
                "start_date": {"type": "string", "description": "YYYY-MM-DD, included"},
                "end_date": {"type": "string", "description": "YYYY-MM-DD, not included"},
                "borough": {
                    "type": "string",
                    "enum": ["BRONX", "BROOKLYN", "MANHATTAN", "QUEENS", "STATEN ISLAND"],
                    "description": "Optional. Leave out for citywide.",
                },
                "limit": {"type": "integer", "description": "Optional. Default 10."},
            },
            "required": ["column", "start_date", "end_date"],
        },
    },
    {
        "name": "daily_counts",
        "description": (
            "Count NYC 311 requests for each day, citywide, optionally for one "
            "complaint type. Use for questions about daily volume or trends over time."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "start_date": {"type": "string", "description": "YYYY-MM-DD, included"},
                "end_date": {"type": "string", "description": "YYYY-MM-DD, not included"},
                "complaint_type": {
                    "type": "string",
                    "description": "Optional exact name, e.g. 'Heat/Hot Water'",
                },
            },
            "required": ["start_date", "end_date"],
        },
    },
    {
        "name": "get_weather",
        "description": (
            "Get the daily low and high temperature in New York City, in Fahrenheit. "
            "Use when a question involves weather, cold, or heat, or whether "
            "complaints moved with temperature. Covers roughly the last 3 months."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "start_date": {"type": "string", "description": "YYYY-MM-DD, included"},
                "end_date": {"type": "string", "description": "YYYY-MM-DD, not included"},
            },
            "required": ["start_date", "end_date"],
        },
    },
    {
        "name": "percent_change",
        "description": (
            "Calculate the percent change from an old number to a new one, and the "
            "new number as a multiple of the old. Always use this before stating how "
            "much something rose or fell, including words like 'doubled' or 'tripled'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "old": {"type": "number", "description": "The earlier or baseline value"},
                "new": {"type": "number", "description": "The later or comparison value"},
            },
            "required": ["old", "new"],
        },
    },
]

# 3. REGISTER each tool, matching the name the model uses to the real function.
FUNCTIONS = {
    "counts_by": counts_by,
    "daily_counts": daily_counts,
    "get_weather": get_weather,
    "percent_change": percent_change,
}


def run_tool(name, inputs):
    """Run one tool. Returns (text for the model, whether it failed)."""
    try:
        return json.dumps(FUNCTIONS[name](**inputs)), False
    except Exception as e:
        return f"{type(e).__name__}: {e}", True


def ask(question, messages, on_step=print):
    """Answer one question. `messages` is the conversation so far, and it grows.

    `on_step` is called with a short note for each tool call. It defaults to print.
    """
    messages.append({"role": "user", "content": question})

    for step in range(1, MAX_STEPS + 1):
        response = client.messages.create(
            model=MODEL,
            max_tokens=2048,
            system=(
                f"You answer questions about NYC 311 data. Today is {date.today()}. "
                "Use only numbers returned by your tools, and state the dates covered. "
                "If your tools can't answer the question, say so. "
                "Describe patterns without claiming that one thing caused another. "
                "Politely decline requests unrelated to NYC 311 data."
            ),
            tools=TOOLS,
            messages=messages,
        )

        # No tool requested: this is the final answer
        if response.stop_reason != "tool_use":
            answer = "".join(b.text for b in response.content if b.type == "text")
            answer = answer or f"No answer (stop reason: {response.stop_reason})."
            messages.append({"role": "assistant", "content": answer})
            return answer

        # Remember what the model asked for, run it, and send back the results
        messages.append({"role": "assistant", "content": response.content})
        results = []
        for block in response.content:
            if block.type == "tool_use":
                on_step(f"[step {step}] {block.name} {block.input}")
                output, failed = run_tool(block.name, block.input)
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": output,
                    "is_error": failed,
                })
        messages.append({"role": "user", "content": results})

    answer = "Stopped: reached the step limit."
    messages.append({"role": "assistant", "content": answer})
    return answer


if __name__ == "__main__":
    conversation = []  # the agent's memory, which lasts until you quit
    print("Ask about NYC 311. Type 'new' to start over or 'quit' to stop.")
    while True:
        question = input("\nYou: ").strip()
        if question.lower() == "quit":
            break
        if question.lower() == "new":
            conversation = []
            print("Starting over.")
        elif question:
            print("\nAgent:", ask(question, conversation))
