
# Compliant Lead Email Finder (Instagram → Website)

**What this does**
- Lets you input Instagram usernames (via CSV) or optionally attempt hashtag discovery using the **official Instagram Graph API** (if you have proper Business permissions).
- Extracts emails **only from public company websites** (e.g., contact pages), **not from Instagram**.
- Maintains a SQLite log so the same username/email is **not processed twice**.

**What this does NOT do**
- It does **not** scrape Instagram profiles, "Contact" buttons, or private data. That would violate Instagram's Terms.

## Quickstart (local)

```bash
pip install -r requirements.txt
streamlit run app.py --server.port 8501
```

## Deploy to cloud
- **Streamlit Community Cloud**: just upload this folder and set the app entry to `app.py`.
- **Render/Railway/Fly.io**: create a Python service, add `pip install -r requirements.txt`, and run `streamlit run app.py --server.port 8080 --server.address 0.0.0.0`.

## CSV format
Upload a CSV with headers:
```
username,website,followers,following
acme.lights,https://acmelights.eu,1200,350
...
```

## Filters
- Username substring filter
- Domain allow/deny lists (e.g., allow `@acmelights.eu`, deny freemail domains)
- Crawl depth and concurrency controls

## Compliance notes
- If you use the Instagram Graph API option, you **must** supply your own access token and only access permitted data.
- Always respect robots.txt and website terms when crawling.
- Use emails only for **lawful, consent-based** outreach; include opt-out and honor requests.

## Data storage
- SQLite file `log.db` keeps:
  - `processed_usernames(username)`
  - `emails(username, website, email)` with unique constraint

## Extending
- If you legally obtain the website URL from an Instagram bio (e.g., via IG Graph API fields that you are allowed to fetch), add it to the CSV and re-run the app.
- To integrate other compliant discovery sources (trade directories, your CRM), add a module that returns `[{"username": "...", "website": "https://..."}]`.
