

import os
import re
import time
import queue
import json
import sqlite3
import threading
from dataclasses import dataclass
from typing import List, Optional, Dict, Tuple

import requests
from bs4 import BeautifulSoup
import streamlit as st

from modules.db import Db
from modules.email_crawler import crawl_for_emails
from modules.instagram_discovery import (
    discover_usernames_by_hashtag_via_graph_api,
    normalize_username
)

APP_TITLE = "Compliant Lead Email Finder (Instagram → Website)"
DB_PATH = os.environ.get("DB_PATH", "log.db")

st.set_page_config(page_title=APP_TITLE, page_icon="📧", layout="wide")

# ------------------ Helpers ------------------

def load_csv_usernames(file) -> List[Dict]:
    import csv
    text = file.read().decode("utf-8", errors="ignore")
    rows = []
    reader = csv.DictReader(text.splitlines())
    # Expect a column named 'username' and optional 'website', 'followers', 'following'
    for row in reader:
        rows.append({
            "username": normalize_username(row.get("username", "")),
            "website": (row.get("website") or "").strip(),
            "followers": int(row.get("followers") or 0),
            "following": int(row.get("following") or 0),
        })
    return rows

def clean_domain_list(s: str) -> List[str]:
    return [d.strip().lower() for d in s.split(",") if d.strip()]

# ------------------ UI ------------------

st.title(APP_TITLE)
st.caption("⚠️ This app does **not** scrape Instagram. It only uses the official Instagram Graph API for discovery (optional) and extracts emails from the public websites that *you* are allowed to crawl.")

with st.expander("Legal & Ethical Notes", expanded=False):
    st.markdown(
        """
- This tool is designed to respect Instagram's Terms. It **does not** fetch emails from Instagram profiles or 'contact' buttons.
- If you use the optional Instagram Graph API discovery, you must supply your own valid token and only access data you are permitted to.
- Emails are extracted **only** from publicly visible company websites found by you or in account bios (if you lawfully obtain website URLs).
- Respect robots.txt, terms of use, and applicable laws (e.g., GDPR, CAN-SPAM). Get consent before outreach; provide clear opt-out.
"""
    )

st.subheader("1) Choose how to provide accounts")
data_source = st.radio(
    "Source of Instagram accounts (usernames)",
    ["Upload CSV of usernames/websites", "Discover by Hashtag (Instagram Graph API)"],
)

usernames: List[Dict] = []

if data_source == "Upload CSV of usernames/websites":
    st.write("Upload a CSV with columns: `username` (required), optional: `website`, `followers`, `following`.")
    upload = st.file_uploader("Upload CSV", type=["csv"])
    if upload is not None:
        try:
            usernames = load_csv_usernames(upload)
            st.success(f"Loaded {len(usernames)} rows from CSV.")
        except Exception as e:
            st.error(f"Failed to parse CSV: {e}")

else:
    st.write("Provide a hashtag and an Instagram Graph API token with Business permissions.")
    hashtag = st.text_input("Hashtag (without #)", value="lighting")
    ig_access_token = st.text_input("Instagram Graph API Access Token", type="password") or st.secrets.get("IG_ACCESS_TOKEN", "")
    ig_business_account_id = st.text_input("Your Instagram Business Account ID") or st.secrets.get("IG_BUSINESS_ACCOUNT_ID", "")
    limit_media = st.number_input("Max media to scan for usernames", min_value=10, max_value=2000, value=100, step=10)

    if st.button("Discover Usernames via Graph API"):
        if not (hashtag and ig_access_token and ig_business_account_id):
            st.error("Please provide hashtag, access token, and business account ID.")
        else:
            with st.spinner("Discovering usernames..."):
                try:
                    usernames = discover_usernames_by_hashtag_via_graph_api(
                        hashtag=hashtag,
                        ig_access_token=ig_access_token,
                        ig_business_account_id=ig_business_account_id,
                        max_media=int(limit_media),
                    )
                    st.success(f"Discovered {len(usernames)} unique usernames.")
                except Exception as e:
                    st.error(f"Discovery failed: {e}")

st.subheader("2) Filters & Settings")

username_contains = st.text_input("Filter: username contains (optional)", value="")
allow_domains = clean_domain_list(st.text_input("Only keep emails from these domains (comma-separated, optional)", value=""))
deny_domains = clean_domain_list(st.text_input("Exclude emails from these domains (comma-separated, optional)", value="gmail.com,yahoo.com,hotmail.com,outlook.com"))
max_pages_per_site = st.number_input("Max pages to crawl per site", min_value=1, max_value=50, value=8)
request_timeout = st.number_input("HTTP request timeout (seconds)", min_value=3, max_value=60, value=15)
throttle_seconds = st.number_input("Delay between page requests (seconds)", min_value=0, max_value=10, value=1)
concurrency = st.number_input("Crawl concurrency (threads)", min_value=1, max_value=16, value=4)

st.subheader("3) Run Extraction")

db = Db(DB_PATH)
db.init()

# Filter usernames
def apply_username_filter(items: List[Dict]) -> List[Dict]:
    if not username_contains:
        return items
    needle = username_contains.lower()
    return [x for x in items if needle in (x.get("username") or "").lower()]

usernames = apply_username_filter(usernames)

st.write(f"Ready to process **{len(usernames)}** accounts.")

start = st.button("Start Extraction")
progress = st.empty()
results_placeholder = st.empty()

def process_accounts(accounts: List[Dict]):
    """Main worker: for each account, get website url (if provided) and crawl for emails."""
    found_rows = []

    # Thread-safe queue for websites to crawl
    q = queue.Queue()
    for acc in accounts:
        username = normalize_username(acc.get("username", ""))
        website = (acc.get("website") or "").strip()
        if not username:
            continue
        # Skip already processed usernames
        if db.is_username_processed(username):
            continue
        db.mark_username_processed(username)

        if website:
            q.put((username, website))

    def worker():
        while True:
            try:
                username, website = q.get_nowait()
            except queue.Empty:
                break
            try:
                emails = crawl_for_emails(
                    start_url=website,
                    max_pages=int(max_pages_per_site),
                    request_timeout=int(request_timeout),
                    throttle_seconds=float(throttle_seconds)
                )

                # Domain filters
                filtered = []
                for em in emails:
                    dom = em.split("@")[-1].lower()
                    if allow_domains and dom not in allow_domains:
                        continue
                    if deny_domains and dom in deny_domains:
                        continue
                    filtered.append(em)

                for em in set(filtered):
                    # Dedup across runs
                    if db.insert_email(username, website, em):
                        found_rows.append({"username": username, "website": website, "email": em})
            finally:
                q.task_done()

    threads = []
    for _ in range(int(concurrency)):
        t = threading.Thread(target=worker, daemon=True)
        t.start()
        threads.append(t)

    for t in threads:
        t.join()

    return found_rows

if start:
    with st.spinner("Extracting emails from provided websites..."):
        rows = process_accounts(usernames)
        st.success(f"Done. New unique emails found: {len(rows)}")
        if rows:
            import pandas as pd
            df = pd.DataFrame(rows)
            results_placeholder.dataframe(df, use_container_width=True)
            st.download_button("Download results as CSV", df.to_csv(index=False).encode("utf-8"), "emails.csv", "text/csv")

st.caption("Database file: `log.db` (contains processed usernames and deduped emails).")

