import os
import time
from datetime import datetime

import boto3
import streamlit as st
from botocore.exceptions import BotoCoreError, ClientError

# USD per request, S3 Standard eu-west-1. PUT and LIST: $0.005 per 1,000. DELETE is free.
PRICES = {
    "list_buckets": 0.005 / 1000,
    "put_object": 0.005 / 1000,
    "list_objects_v2": 0.005 / 1000,
    "delete_object": 0.0,
}

# What the app did behind the scenes. Kept in session_state so it survives reruns (every click is a rerun)
if "under_the_hood" not in st.session_state:
    st.session_state.under_the_hood = []
under_the_hood = st.session_state.under_the_hood


def add_under_the_hood(timestamp, service, event, comment):
    under_the_hood.append({"Time": timestamp, "Service": service, "Event": event, "Comment": comment})


def display_under_the_hood():
    with st.expander("Under the hood"):
        st.dataframe(under_the_hood, hide_index=True)


# Same timing + logging as list_buckets in class, but reusable for every S3 call
def call_s3(s3, operation, **kwargs):
    start = time.perf_counter()
    response = getattr(s3, operation)(**kwargs)
    latency_ms = (time.perf_counter() - start) * 1000
    est_cost = PRICES[operation]
    add_under_the_hood(
        datetime.now(), "s3", operation,
        f"request ID {response['ResponseMetadata']['RequestId']}, {latency_ms:.0f} ms, ~${est_cost:.6f}",
    )
    return response


def list_files(s3, bucket):
    response = call_s3(s3, "list_objects_v2", Bucket=bucket)
    # Empty bucket has no "Contents" key
    return [
        {"Name": obj["Key"], "Size (bytes)": obj["Size"], "Last modified": obj["LastModified"]}
        for obj in response.get("Contents", [])
    ]


# Draws into a placeholder so we can redraw the table after a delete
def show_files(slot, files):
    with slot.container():
        if files:
            st.dataframe(
                files,
                hide_index=True,
                column_config={"Last modified": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm:ss")},
            )
        else:
            st.info("This bucket is empty.")


st.set_page_config(page_title="S3 upload", page_icon="🪣")
st.title("🪣 S3 upload")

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

# Creating the client doesn't call AWS, so it can sit outside the try
s3 = boto3.client("s3")

# 1. Pick a bucket (dropdown replaces the class table, metric and chart)
try:
    response = call_s3(s3, "list_buckets")
except (ClientError, BotoCoreError) as e:
    st.error(f"Could not list the buckets: {e}")
    st.stop()

bucket_names = [bucket["Name"] for bucket in response["Buckets"]]
bucket = st.selectbox("Bucket", bucket_names)
if bucket is None:
    st.info("There are no buckets in this account.")
    display_under_the_hood()
    st.stop()

# 2. Upload a file (button disabled until a file is picked)
st.subheader("Upload a file")
uploaded_file = st.file_uploader("Choose a file")
if st.button("Upload", disabled=uploaded_file is None):
    try:
        call_s3(s3, "put_object", Bucket=bucket, Key=uploaded_file.name, Body=uploaded_file.getvalue())
        st.success(f"Uploaded {uploaded_file.name} to {bucket}.")
    except (ClientError, BotoCoreError) as e:
        st.error(f"Could not upload the file: {e}")

# 3. List the files. After the upload, so a new file shows up without a reload
st.subheader(f"Files in {bucket}")
table_slot = st.empty()
try:
    files = list_files(s3, bucket)
except (ClientError, BotoCoreError) as e:
    st.error(f"Could not list the files: {e}")
    display_under_the_hood()
    st.stop()
show_files(table_slot, files)

# 4. Delete a file
if files:
    st.subheader("Delete a file")
    file_to_delete = st.selectbox("File", [f["Name"] for f in files])
    if st.button("Delete"):
        try:
            call_s3(s3, "delete_object", Bucket=bucket, Key=file_to_delete)
            st.success(f"Deleted {file_to_delete} from {bucket}.")
            # Redraw instead of st.rerun(), which would wipe the Under the hood log
            show_files(table_slot, list_files(s3, bucket))
        except (ClientError, BotoCoreError) as e:
            st.error(f"Could not delete the file: {e}")

display_under_the_hood()
