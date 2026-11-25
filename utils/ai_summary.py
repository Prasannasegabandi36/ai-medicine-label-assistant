"""Show a complete source paragraph. Optional AI may pick its index, never its wording."""

import json
import os


def validated_index(raw, count):
    try:
        index = json.loads(raw)
    except (TypeError, ValueError):
        return 0
    return index if type(index) is int and 0 <= index < count else 0


def select_use_excerpt(paragraphs):
    if not paragraphs:
        return None
    key = os.getenv("GROQ_API_KEY")
    if not key or len(paragraphs) == 1:
        return paragraphs[0]
    from groq import Groq
    options = paragraphs[:6]
    try:
        response = Groq(api_key=key, timeout=5, max_retries=0).chat.completions.create(
            model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
            messages=[
                {"role": "system", "content": "Select the paragraph most useful for understanding the labeled use. Return only its zero-based integer index."},
                {"role": "user", "content": json.dumps([p[:700] for p in options])},
            ], temperature=0, max_tokens=8,
        )
        index = validated_index(response.choices[0].message.content, len(options))
    except Exception:
        index = 0
    return options[index]
