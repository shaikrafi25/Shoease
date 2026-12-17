
import os
import json
import streamlit as st
from dotenv import load_dotenv

# Load local environment variables
load_dotenv()

st.set_page_config(
    page_title="ShopAssist AI",
    page_icon="🛍️",
    layout="centered"
)

# Load Groq API key
api_key = os.getenv("GROQ_API_KEY")

if not api_key:
    try:
        api_key = st.secrets["GROQ_API_KEY"]
        os.environ["GROQ_API_KEY"] = api_key
    except Exception:
        st.error("GROQ_API_KEY is missing. Configure it in Streamlit Secrets.")
        st.stop()

# Import project modules
from agent import client, MODEL, TOOL_SCHEMAS, SYSTEM_PROMPT
from tools import run_tool
from db import DB_PATH
from generate_data import generate_data

# Initialize database if it does not exist
if not DB_PATH.exists():
    generate_data()

st.title("🛍️ ShopAssist AI")
st.subheader("Your Intelligent Shopping Assistant")
st.write("Ask me about orders, refunds, cancellations, warranties and support.")

# Initialize chat history
if "messages" not in st.session_state:
    st.session_state.messages = [
        {"role": "system", "content": SYSTEM_PROMPT}
    ]

if "pending_action" not in st.session_state:
    st.session_state.pending_action = None

DANGEROUS_TOOLS = {
    "issue_refund",
    "cancel_order",
    "claim_warranty"
}


def run_agent():
    while True:
        response = client.chat.completions.create(
            model=MODEL,
            messages=st.session_state.messages,
            tools=TOOL_SCHEMAS,
            tool_choice="auto",
            temperature=0.2
        )

        assistant_message = response.choices[0].message

        st.session_state.messages.append(
            assistant_message.model_dump(exclude_none=True)
        )

        if not assistant_message.tool_calls:
            return

        for tool_call in assistant_message.tool_calls:
            tool_name = tool_call.function.name
            arguments = json.loads(
                tool_call.function.arguments
            )

            # Require customer confirmation for sensitive actions
            if tool_name in DANGEROUS_TOOLS:
                st.session_state.pending_action = {
                    "name": tool_name,
                    "arguments": arguments,
                    "tool_call_id": tool_call.id
                }
                return

            result = run_tool(tool_name, arguments)

            st.session_state.messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(result, default=str)
            })


# Display previous conversation
for message in st.session_state.messages:
    if message["role"] in ("user", "assistant"):
        if message.get("content"):
            with st.chat_message(message["role"]):
                st.markdown(message["content"])


# Display confirmation request
pending = st.session_state.pending_action

if pending:
    st.warning(
        f"Confirmation required: {pending['name']}"
    )

    st.write("Action details:")
    st.json(pending["arguments"])

    col1, col2 = st.columns(2)

    with col1:
        if st.button("Confirm", type="primary"):
            result = run_tool(
                pending["name"],
                pending["arguments"]
            )

            st.session_state.messages.append({
                "role": "tool",
                "tool_call_id": pending["tool_call_id"],
                "content": json.dumps(result, default=str)
            })

            st.session_state.pending_action = None

            with st.spinner("Processing..."):
                run_agent()

            st.rerun()

    with col2:
        if st.button("Cancel"):
            st.session_state.messages.append({
                "role": "tool",
                "tool_call_id": pending["tool_call_id"],
                "content": json.dumps({
                    "success": False,
                    "message": "Customer cancelled the action."
                })
            })

            st.session_state.pending_action = None

            run_agent()
            st.rerun()


# Chat input
if prompt := st.chat_input("Ask ShopAssist something..."):

    if st.session_state.pending_action:
        st.warning("Please confirm or cancel the pending action first.")

    else:
        st.session_state.messages.append({
            "role": "user",
            "content": prompt
        })

        with st.chat_message("user"):
            st.markdown(prompt)

        with st.spinner("ShopAssist is thinking..."):
            try:
                run_agent()

                if st.session_state.pending_action:
                    st.rerun()

                st.rerun()

            except Exception as error:
                st.error(f"Error: {error}")

# Sidebar
with st.sidebar:
    st.title("ShopAssist")
    st.write("AI Customer Support")

    if st.button("Clear Chat"):
        st.session_state.messages = [
            {"role": "system", "content": SYSTEM_PROMPT}
        ]
        st.session_state.pending_action = None
        st.rerun()
