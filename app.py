import json
import os
import re
import requests
import streamlit as st

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "openrouter/free"

st.set_page_config(page_title="AI Quiz Generator", page_icon="🧠", layout="centered")
st.title("AI Quiz Generator")
st.caption("Generate multiple-choice quizzes on any topic or study text using OpenRouter free models.")


def get_api_key() -> str:
    env_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if env_key:
        return env_key
    return st.session_state.get("openrouter_api_key", "").strip()


def extract_json_array(raw_text: str) -> list[dict]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text.strip(), flags=re.MULTILINE)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\[.*\]", cleaned, flags=re.DOTALL)
        if not match:
            raise ValueError("Model did not return valid JSON.")
        data = json.loads(match.group(0))

    if not isinstance(data, list) or not data:
        raise ValueError("Quiz payload must be a non-empty list of questions.")
    return data


def generate_quiz(
    api_key: str,
    model: str,
    source_material: str,
    num_questions: int,
    difficulty: str,
) -> list[dict]:
    system_prompt = (
        "You are a precise quiz generator. Return ONLY a raw JSON array—no markdown fences, "
        "no intro or outro text. Each item must be an object with keys: "
        '"question" (string), "options" (array of exactly 4 strings), '
        '"answer_index" (integer 0-3), and "explanation" (short string).'
    )
    user_prompt = (
        f"Create {num_questions} {difficulty} multiple-choice questions based on this input:\n"
        f"{source_material.strip()}"
    )

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "X-Title": "AI Quiz Generator",
    }
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.4,
    }

    resp = requests.post(OPENROUTER_URL, headers=headers, json=payload, timeout=60)
    if resp.status_code != 200:
        raise RuntimeError(f"OpenRouter error ({resp.status_code}): {resp.text}")

    content = resp.json()["choices"][0]["message"]["content"]
    return extract_json_array(content)


with st.sidebar:
    st.header("Settings")
    if not os.getenv("OPENROUTER_API_KEY"):
        st.text_input(
            "OpenRouter API Key",
            type="password",
            key="openrouter_api_key",
            help="Or set OPENROUTER_API_KEY in your environment before running Streamlit.",
        )
    else:
        st.success("Using OPENROUTER_API_KEY from environment.")

    model = st.text_input(
        "Free Model ID",
        value=DEFAULT_MODEL,
        help="Default is openrouter/free; you can also enter any :free model ID from OpenRouter.",
    )
    num_questions = st.slider("Number of questions", min_value=3, max_value=15, value=5)
    difficulty = st.selectbox("Difficulty", ["Easy", "Medium", "Hard"], index=1)

source_material = st.text_area(
    "Topic or study notes",
    height=150,
    placeholder="Example: Three-phase induction motors — slip, synchronous speed, and star-delta starting...",
)

if st.button("Generate Quiz", type="primary"):
    api_key = get_api_key()
    if not api_key:
        st.error("Please enter your OpenRouter API key in the sidebar or set OPENROUTER_API_KEY.")
    elif not source_material.strip():
        st.error("Please enter a topic or some study notes first.")
    else:
        with st.spinner("Generating quiz..."):
            try:
                st.session_state["quiz"] = generate_quiz(
                    api_key=api_key,
                    model=model.strip() or DEFAULT_MODEL,
                    source_material=source_material,
                    num_questions=num_questions,
                    difficulty=difficulty,
                )
                st.session_state["submitted"] = False
            except Exception as exc:
                st.error(str(exc))

quiz = st.session_state.get("quiz")
if quiz:
    st.divider()
    user_answers: list[int | None] = []

    for idx, item in enumerate(quiz):
        st.subheader(f"Q{idx + 1}. {item['question']}")
        options = item["options"]
        choice = st.radio(
            "Choose an answer:",
            options=options,
            index=None,
            key=f"q_{idx}",
            label_visibility="collapsed",
        )
        user_answers.append(options.index(choice) if choice in options else None)

    if st.button("Submit Answers"):
        st.session_state["submitted"] = True

    if st.session_state.get("submitted"):
        score = 0
        for idx, item in enumerate(quiz):
            correct_idx = int(item["answer_index"])
            picked_idx = user_answers[idx]
            if picked_idx == correct_idx:
                score += 1
                st.success(f"Q{idx + 1}: Correct — {item.get('explanation', '')}")
            else:
                correct_text = item["options"][correct_idx]
                st.error(
                    f"Q{idx + 1}: Incorrect. Correct answer: **{correct_text}**. "
                    f"{item.get('explanation', '')}"
                )
        st.info(f"Final Score: **{score} / {len(quiz)}**")