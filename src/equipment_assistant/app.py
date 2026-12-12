"""Streamlit entry point for the equipment booking assistant."""

import logging

import streamlit as st

from equipment_assistant.logging_config import configure_logging
from equipment_assistant.ui.helpers import settings
from equipment_assistant.ui.layout import main

configure_logging("streamlit-app")
st.set_page_config(page_title=settings.app_title, page_icon="🧰", layout="wide")
main()
