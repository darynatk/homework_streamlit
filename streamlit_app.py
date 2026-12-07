import os
import time
from collections import Counter
from datetime import datetime

import boto3
import streamlit as st
from botocore.exceptions import BotoCoreError, ClientError

# Estimated price per request in USD (S3 in eu-west-1: $0.005 per 1,000 LIST requests)
PRICES = {"list_buckets": 0.005 / 1000}

# What the app did behind the scenes while drawing the page
under_the_hood = []


def add_under_the_hood(timestamp, service, event, comment):
    under_the_hood.append({"Time": timestamp, "Service": service, "Event": event, "Comment": comment})


def display_under_the_hood():
    with st.expander("Under the hood"):
        st.dataframe(under_the_hood, hide_index=True)


st.set_page_config(page_title="My S3 buckets", page_icon="🪣")
st.title("🪣 My S3 buckets")

# Stop with an error if an environment variable is missing
required = ["APP_USERNAME", "APP_PASSWORD", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_DEFAULT_REGION"]
missing = [name for name in required if not os.environ.get(name)]
if missing:
    st.error(f"Missing environment variables: {', '.join(missing)}")
    st.stop()

# Log in with the username and password from the environment variables
username = st.text_input("Username")
password = st.text_input("Password", type="password")
if username != os.environ["APP_USERNAME"] or password != os.environ["APP_PASSWORD"]:
    st.stop()

# boto3 reads AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY and AWS_DEFAULT_REGION from the environment
try:
    s3 = boto3.client("s3")
    start = time.perf_counter()
    response = s3.list_buckets()
    latency_ms = (time.perf_counter() - start) * 1000
    est_cost = PRICES["list_buckets"]
    add_under_the_hood(
        datetime.now(), "s3", "list_buckets",
        f"request ID {response['ResponseMetadata']['RequestId']}, {latency_ms:.0f} ms, ~${est_cost:.6f}",
    )
except (ClientError, BotoCoreError) as e:
    st.error(f"Could not list the buckets: {e}")
    st.stop()

buckets = response["Buckets"]
st.metric("Buckets", len(buckets))
st.dataframe(
    [{"Name": bucket["Name"], "Created": bucket["CreationDate"]} for bucket in buckets],
    hide_index=True,
    column_config={"Created": st.column_config.DatetimeColumn(format="YYYY-MM-DD")},
)

st.subheader("Buckets created per day")
st.bar_chart(Counter(bucket["CreationDate"].date() for bucket in buckets))

display_under_the_hood()
