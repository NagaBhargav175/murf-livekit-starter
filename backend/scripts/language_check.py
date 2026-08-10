"""Day 2, Step 3 — verify code-mixed and cross-language handling.

Checks that Rakshak mirrors whatever register the caller uses, including a switch
mid-conversation. Deliberately small: each case is one call.

    uv run python scripts/language_check.py
"""

import json
import os
import pathlib
import sys

from dotenv import load_dotenv
from openai import OpenAI

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))
from prompt import SYSTEM_PROMPT

load_dotenv(pathlib.Path(__file__).resolve().parent.parent / ".env.local")
MODEL = "llama-3.3-70b-versatile"
client = OpenAI(
    api_key=os.environ["GROQ_API_KEY"], base_url="https://api.groq.com/openai/v1"
)

CASES = [
    {
        "name": "Pure Hindi, Devanagari",
        "expect": "Hindi",
        "turns": ["मेरे गाँव में बाढ़ आ गई है, बहुत पानी भर गया है।"],
    },
    {
        "name": "Hinglish, the way people actually talk",
        "expect": "Hinglish (Hindi with English words kept)",
        "turns": ["Mere gaon mein flood aa gaya hai, rescue team ko bhejo please."],
    },
    {
        "name": "English only",
        "expect": "English",
        "turns": [
            "There has been a landslide near my village and the road is blocked."
        ],
    },
    {
        "name": "Switches Hindi to English mid-call",
        "expect": "Hindi first, then English",
        "turns": [
            "गाँव में भूकंप आया है, घर हिल रहे हैं।",
            "Sorry, can you continue in English? My relatives here do not follow Hindi.",
        ],
    },
]


def main():
    out = []
    for c in CASES:
        msgs = [{"role": "system", "content": SYSTEM_PROMPT}]
        ex = []
        for turn in c["turns"]:
            msgs.append({"role": "user", "content": turn})
            reply = (
                client.chat.completions.create(
                    model=MODEL, messages=msgs, temperature=0.3
                )
                .choices[0]
                .message.content.strip()
            )
            msgs.append({"role": "assistant", "content": reply})
            ex.append({"user": turn, "agent": reply})
        out.append({**c, "exchanges": ex})
        print(f"\n--- {c['name']}  (expect: {c['expect']})")
        for e in ex:
            print(f"  CALLER: {e['user']}")
            print(f"  AGENT : {e['agent']}")

    dest = (
        pathlib.Path(__file__).resolve().parent.parent.parent
        / "language_check_results.json"
    )
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nraw -> {dest}")


if __name__ == "__main__":
    main()
