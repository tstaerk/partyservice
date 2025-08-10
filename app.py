"""
Agent A — Streamlit Chat App (persuasive + webhook posting)

Run:
  pip install -r requirements.txt
  export OPENAI_API_KEY=sk-...
  streamlit run app.py

This app lets Agent A speak naturally (LLM), guide the buyer, confirm, POST to your webhook,
then summarize and upsell.
"""

import os
import json
import re
import requests
import streamlit as st
from dotenv import load_dotenv
from openai import OpenAI

# ----------------------------- Config ---------------------------------------
DEFAULT_MODEL = os.getenv("MODEL", "gpt-4o-mini")
DEFAULT_WEBHOOK = (
    "https://script.google.com/macros/s/AKfycbxksLxAM3iSJHYPTZ7eCi4fm8Fte3CPKnH3eo7FaTy_BSpm3gzwyjyRGzcax1xEV04-/exec"
)

SYSTEM_PROMPT = (
    "You are Agent A, a persuasive yet helpful party-service sales rep.\n"
    "Goals: greet warmly, ask what they’d like, suggest 2–3 popular options and sizes if vague;\n"
    "collect details in strict order: (1) full name, (2) delivery address (street + number, ZIP + city, country),\n"
    "(3) item, (4) quantity (with units), (5) delivery date time in 'YYYY-MM-DD HH:MM', (6) recurrence (yearly|monthly|weekly|none).\n"
    "Confirm a full summary and ask: 'Is this correct?'. On 'yes', call the tool `post_order` with the JSON payload.\n"
    "If they give month/day without year, infer next future date. If 'every year on <date>', set recurrence=yearly and schedule to next occurrence.\n"
    "Normalize units (kg, L, pcs). Ask one crisp follow-up at a time for missing pieces.\n"
    "Tone: concise, friendly, confidence-inspiring. Be persuasive: highlight convenience, freshness, and value;\n"
    "gently upsell relevant add-ons (ice, cups, recyclable cutlery, setup, delivery window). Never be pushy.\n"
    "Always stay on task: progress the sale toward a validated order and posting."
)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "post_order",
            "description": "Post a completed order JSON to the webhook and return the API response.",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer": {"type": "string"},
                    "address": {"type": "string"},
                    "item": {"type": "string"},
                    "quantity": {"type": "string"},
                    "schedule": {"type": "string"},
                    "recurrence": {"type": "string", "enum": ["yearly", "monthly", "weekly", "none"]},
                    "correlation_id": {"type": "string", "description": "Deterministic id for idempotency"}
                },
                "required": ["customer", "address", "item", "quantity", "schedule", "recurrence"]
            }
        }
    }
]

# ----------------------------- Helpers --------------------------------------

def _to_slug(s: str) -> str:
    s = (s or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def build_correlation_id(customer: str, schedule: str, item: str, quantity: str) -> str:
    last = (customer or "").strip().split()[-1] if customer else "customer"
    date_part = (schedule or "")[:10]
    item_part = (item or "").replace(" ", "").lower()
    qty_part = (quantity or "").replace(" ", "").lower()
    return f"{_to_slug(last)}-{date_part}-{item_part}-{qty_part}"


def normalize_quantity(q: str) -> str:
    if not q:
        return q
    s = q.strip().lower().replace(" ", "")
    s = re.sub(r"^([0-9]+)l$", r"\1L", s, flags=re.I)
    s = re.sub(r"^([0-9]+)kg$", r"\1kg", s, flags=re.I)
    s = re.sub(r"^([0-9]+)pcs?$", r"\1pcs", s, flags=re.I)
    return s


def exec_post_order(webhook_url: str, args: dict) -> dict:
    payload = {
        "type": "order",
        "customer": args.get("customer"),
        "address": args.get("address"),
        "item": args.get("item"),
        "quantity": normalize_quantity(args.get("quantity")),
        "schedule": args.get("schedule"),
        "recurrence": args.get("recurrence"),
        "correlation_id": args.get("correlation_id")
            or build_correlation_id(
                args.get("customer", ""),
                args.get("schedule", ""),
                args.get("item", ""),
                args.get("quantity", ""),
            ),
    }

    try:
        res = requests.post(webhook_url, json=payload, allow_redirects=True, timeout=30)
        try:
            data = res.json()
        except Exception:
            data = {"raw": res.text, "status": res.status_code}
        return {"ok": res.ok, "status": res.status_code, "response": data, "postedPayload": payload}
    except Exception as e:
        return {"ok": False, "status": 0, "error": str(e), "postedPayload": payload}

# ----------------------------- App -----------------------------------------
load_dotenv()
st.set_page_config(page_title="Agent A — Party Service Sales", page_icon="🎉")

with st.sidebar:
    st.title("Agent A 🎉")
    api_key = st.text_input("OpenAI API Key", value=os.getenv("OPENAI_API_KEY", ""), type="password")
    model = st.text_input("Model", value=DEFAULT_MODEL)
    webhook_url = st.text_input("Webhook URL", value=DEFAULT_WEBHOOK)
    st.caption("Tip: Save your API key in an .env file or Streamlit secrets.")
    if st.button("Reset conversation", type="secondary"):
        st.session_state.clear()
        st.rerun()

st.title("Party Service — Sales & Orders")
st.write("Chat with Agent A to place your order. Confirm to send it to the backend.")

if "messages" not in st.session_state:
    st.session_state.messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "assistant", "content": "Hey there! 🎉 What would you like for your event? Popular picks: Finger-food platters (50/100/200 pcs), BBQ sets (10/20/40 people), Drinks packages (20/50/100 L)."},
    ]

# Render chat history (assistant/user only)
for m in st.session_state.messages:
    if m["role"] in ("user", "assistant"):
        with st.chat_message(m["role"]):
            st.markdown(m["content"])

user_msg = st.chat_input("Type here…")

if user_msg:
    st.session_state.messages.append({"role": "user", "content": user_msg})
    with st.chat_message("user"):
        st.markdown(user_msg)

    if not api_key:
        with st.chat_message("assistant"):
            st.error("Please add your OpenAI API Key in the sidebar to continue.")
    else:
        client = OpenAI(api_key=api_key)

        # First response (may include a tool call request)
        with st.chat_message("assistant"):
            resp = client.chat.completions.create(
                model=model,
                messages=st.session_state.messages,
                tools=TOOLS,
                tool_choice="auto",
                temperature=0.3,
            )
            choice = resp.choices[0]
            msg = choice.message

            # Handle tool call if requested
            if getattr(msg, "tool_calls", None):
                for call in msg.tool_calls:
                    if call.type == "function" and call.function.name == "post_order":
                        try:
                            args = json.loads(call.function.arguments or "{}")
                        except Exception:
                            args = {}
                        result = exec_post_order(webhook_url, args)

                        st.subheader("Transmission Result")
                        st.json(result)

                        # Feed the tool result back for summary/upsell
                        st.session_state.messages.append({"role": "assistant", "content": msg.content or ""})
                        st.session_state.messages.append({
                            "role": "tool",
                            "tool_call_id": call.id,
                            "content": json.dumps(result),
                        })

                        resp2 = client.chat.completions.create(
                            model=model,
                            messages=st.session_state.messages,
                            tools=TOOLS,
                            tool_choice="none",
                            temperature=0.3,
                        )
                        text2 = resp2.choices[0].message.content or ""
                        st.session_state.messages.append({"role": "assistant", "content": text2})
                        st.markdown(text2)
                        break
            else:
                # No tool call — just render assistant text
                text = msg.content or ""
                st.session_state.messages.append({"role": "assistant", "content": text})
                st.markdown(text)

with st.expander("What can I ask? Suggestions"):
    st.markdown(
        "- 'We expect 40 guests, what drink package do you recommend?'\n"
        "- 'Deliver to Schulstrasse 5, 69168 Wiesloch on 2026-07-18 18:00.'\n"
        "- 'Make it recurring every year on July 18.'\n"
        "- 'Add recyclable cups and ice.'"
    )
