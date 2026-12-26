"""Public web page for the NYC 311 agent. Run locally with: streamlit run app.py"""
import os
from datetime import date

import anthropic
import streamlit as st

MAX_QUESTIONS_PER_VISIT = 10
MAX_QUESTIONS_PER_DAY = 200  # across all visitors; resets if the app restarts
MAX_QUESTION_LENGTH = 500

st.set_page_config(page_title="NYC 311 Agent", page_icon="🗽")

# On the host, the key comes from its private secrets. Locally, from your Terminal.
if "ANTHROPIC_API_KEY" not in os.environ:
    try:
        os.environ["ANTHROPIC_API_KEY"] = st.secrets["ANTHROPIC_API_KEY"]
    except (FileNotFoundError, KeyError):
        st.error("The app isn't set up yet: no API key found.")
        st.stop()

from agent import ask  # noqa: E402  (imported after the key is available)


@st.cache_resource
def daily_usage():
    """One counter shared by every visitor."""
    return {"day": None, "count": 0}


def limit_reached():
    """Return a message if a limit has been hit, otherwise None."""
    usage = daily_usage()
    if usage["day"] != date.today():
        usage.update(day=date.today(), count=0)
    if st.session_state.asked >= MAX_QUESTIONS_PER_VISIT:
        return "You've reached the question limit for this visit. Thanks for trying it!"
    if usage["count"] >= MAX_QUESTIONS_PER_DAY:
        return "The app has reached today's question limit. Please come back tomorrow."
    return None


# Each visitor gets a separate conversation
st.session_state.setdefault("messages", [])  # what the model sees
st.session_state.setdefault("chat", [])      # what the page shows
st.session_state.setdefault("asked", 0)

st.title("NYC 311 Agent")
st.write(
    "Ask about New York City 311 service requests, such as *What did Queens "
    "complain about most last week?*"
)
st.caption(
    "Answers are AI-generated and can be wrong. Don't enter personal information. "
    "Unofficial; not affiliated with the City of New York. "
    "Data: [NYC Open Data](https://data.cityofnewyork.us/d/erm2-nwe9). "
    "Weather: [Open-Meteo](https://open-meteo.com/)."
)

if st.button("New conversation"):
    st.session_state.messages = []
    st.session_state.chat = []

for role, text in st.session_state.chat:
    st.chat_message(role).markdown(text)

question = st.chat_input("Ask a question", max_chars=MAX_QUESTION_LENGTH)
if question:
    st.chat_message("user").markdown(question)
    problem = limit_reached()
    if problem:
        st.warning(problem)
        st.stop()

    st.session_state.asked += 1
    daily_usage()["count"] += 1
    before = len(st.session_state.messages)

    with st.chat_message("assistant"):
        try:
            with st.status("Looking up the data...") as status:
                answer = ask(question, st.session_state.messages, on_step=st.text)
                status.update(label="Done", state="complete")
            st.markdown(answer)
            st.session_state.chat += [("user", question), ("assistant", answer)]
        except anthropic.APIError as e:
            print(f"API error: {type(e).__name__}: {e}")  # visible only in the app's logs
            del st.session_state.messages[before:]  # forget the failed question
            st.error("Something went wrong. Please try again in a minute.")
