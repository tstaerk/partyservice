import streamlit as st
import json
import requests
import os
from openai import OpenAI

WEBHOOK = "https://script.google.com/macros/s/AKfycbxksLxAM3iSJHYPTZ7eCi4fm8Fte3CPKnH3eo7FaTy_BSpm3gzwyjyRGzcax1xEV04-/exec"
MODEL = os.getenv("MODEL", "gpt-4o-mini")
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

def build_correlation_id(order):
    last_name = order["customer"].strip().split(" ")[-1].lower()
    date_part = order["schedule"][:10]
    item_part = order["item"].replace(" ", "").lower()
    qty_part = order["quantity"].replace(" ", "").lower()
    return f"{last_name}-{date_part}-{item_part}-{qty_part}"

def post_order(order):
    payload = {
        "type": "order",
        **order,
        "correlation_id": build_correlation_id(order)
    }
    res = requests.post(WEBHOOK, json=payload)
    try:
        return res.json()
    except:
        return {"status": res.status_code, "text": res.text}

st.title("Agent A — Party Service Sales Rep")

if "order" not in st.session_state:
    st.session_state.order = {
        "customer": "",
        "address": "",
        "item": "",
        "quantity": "",
        "schedule": "",
        "recurrence": "none"
    }

st.session_state.order["customer"] = st.text_input("Full Name", st.session_state.order["customer"])
st.session_state.order["address"] = st.text_input("Delivery Address", st.session_state.order["address"])
st.session_state.order["item"] = st.text_input("Item", st.session_state.order["item"])
st.session_state.order["quantity"] = st.text_input("Quantity (e.g., 100L, 50kg)", st.session_state.order["quantity"])
st.session_state.order["schedule"] = st.text_input("Schedule (YYYY-MM-DD HH:MM)", st.session_state.order["schedule"])
st.session_state.order["recurrence"] = st.selectbox("Recurrence", ["none", "yearly", "monthly", "weekly"], index=["none", "yearly", "monthly", "weekly"].index(st.session_state.order["recurrence"]))

if st.button("Submit Order"):
    if all(st.session_state.order.values()):
        result = post_order(st.session_state.order)
        st.success("Order sent!")
        st.json(result)
    else:
        st.error("Please fill in all fields.")
