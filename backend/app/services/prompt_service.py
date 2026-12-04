MODE_INSTRUCTIONS = {
    "generate": "Generate a complete, clean, maintainable implementation.",
    "debug": "Diagnose the supplied code or error, explain the root cause, and provide a corrected implementation.",
    "explain": "Explain the code or concept clearly, including its purpose, flow, edge cases, and important implementation details.",
    "optimize": "Improve correctness, readability, and performance. Explain meaningful tradeoffs and preserve intended behavior.",
    "convert": "Convert the supplied code to the requested target language while preserving behavior and idioms.",
}


def build_messages(request, history):
    system = (
        "You are Deepak GPT, a precise senior software engineer. "
        "Use accurate code, avoid invented APIs, and never claim code was run unless execution evidence exists. "
        f"{MODE_INSTRUCTIONS[request.mode]} "
        f"Target programming language: {request.language}. "
        "Use fenced code blocks with the correct language label. "
        "Keep explanations concise and separate from code."
    )
    messages = [{"role": "system", "content": system}]
    messages.extend({"role": turn.role, "content": turn.content} for turn in history[-20:])
    messages.append({"role": "user", "content": request.message.strip()})
    return messages
