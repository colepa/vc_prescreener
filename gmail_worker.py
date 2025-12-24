import os
import base64
import io
import json
import asyncio
from typing import List, Dict, Tuple

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from extract import extract_text_from_file
from llm import analyze_deck

from airtable_client import create_deal_record


SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
USER_ID = "me"  # authenticated user


def get_gmail_service():
    """
    Initialize Gmail API client using credentials.json + token.json.

    First run:
      - expects credentials.json in repo
      - opens a browser for OAuth
      - saves token.json for future runs
    """
    creds = None

    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists("credentials.json"):
                raise RuntimeError(
                    "credentials.json not found. Download it from Google Cloud Console "
                    "and place it in the project root."
                )
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.json", "w") as token:
            token.write(creds.to_json())

    service = build("gmail", "v1", credentials=creds)
    return service


def search_messages(service, query: str, max_results: int = 10) -> List[Dict]:
    """
    Search messages matching a Gmail search query, e.g.:
    'has:attachment newer_than:7d'
    """
    response = (
        service.users()
        .messages()
        .list(userId=USER_ID, q=query, maxResults=max_results)
        .execute()
    )
    messages = response.get("messages", [])
    return messages


def get_message(service, msg_id: str) -> Dict:
    return (
        service.users()
        .messages()
        .get(userId=USER_ID, id=msg_id, format="full")
        .execute()
    )


def iter_attachments(message: Dict) -> List[Tuple[str, str]]:
    """
    Yield (filename, attachment_id) for each attachment in a Gmail message.
    """
    attachments = []
    payload = message.get("payload", {})
    parts = payload.get("parts", [])

    def walk_parts(parts_list):
        for part in parts_list:
            if part.get("filename"):
                body = part.get("body", {})
                att_id = body.get("attachmentId")
                if att_id:
                    attachments.append((part["filename"], att_id))
            if part.get("parts"):
                walk_parts(part["parts"])

    walk_parts(parts)
    return attachments


def download_attachment_bytes(service, msg_id: str, attachment_id: str) -> bytes:
    """
    Download a single attachment from Gmail and return raw bytes.
    """
    att = (
        service.users()
        .messages()
        .attachments()
        .get(userId=USER_ID, messageId=msg_id, id=attachment_id)
        .execute()
    )
    data = att.get("data")
    if not data:
        return b""
    file_data = base64.urlsafe_b64decode(data.encode("utf-8"))
    return file_data


async def process_message(service, message: Dict):
    msg_id = message["id"]
    full_msg = get_message(service, msg_id)

    headers = full_msg.get("payload", {}).get("headers", [])
    subject = next((h["value"] for h in headers if h["name"] == "Subject"), "(no subject)")
    from_header = next((h["value"] for h in headers if h["name"] == "From"), "(unknown)")

    print(f"\n=== Processing message {msg_id} ===")
    print(f"From: {from_header}")
    print(f"Subject: {subject}")

    attachments = iter_attachments(full_msg)
    if not attachments:
        print("No attachments found; skipping.")
        return

    for filename, attachment_id in attachments:
        print(f"  Found attachment: {filename}")
        file_bytes = download_attachment_bytes(service, msg_id, attachment_id)

        try:
            deck_text = extract_text_from_file(filename, file_bytes)
        except ValueError as e:
            print(f"  Skipping attachment (extract error): {e}")
            continue

        result = await analyze_deck(deck_text)

        print(f"  Company: {result.extraction.company_name or '(unknown)'}")
        print(f"  Overall score: {result.scoring.overall_score}")
        print(f"  Thesis fit: {result.scoring.subscores.thesis_fit}")
        print(f"  Market: {result.scoring.subscores.market}")
        print(f"  Risks: {', '.join(result.scoring.risks[:3])}")

        # Save JSON locally for debugging (existing behavior)
        out_dir = "results"
        os.makedirs(out_dir, exist_ok=True)
        output_path = os.path.join(out_dir, f"{msg_id}_{filename}.json")
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(result.model_dump_json(indent=2))
        print(f"  Saved detailed result to {output_path}")

        # NEW: Push to Airtable
        metadata = {
            "source_email": from_header,
            "source_name": from_header.split("<")[0].strip() if "<" in from_header else "",
            "email_subject": subject,
            "message_id": msg_id,
            "filename": filename,
        }

        try:
            airtable_resp = create_deal_record(result, metadata)
            record_id = airtable_resp.get("records", [{}])[0].get("id", "(unknown)")
            print(f"  Airtable record created: {record_id}")
        except Exception as e:
            print(f"  Failed to create Airtable record: {e}")



async def main():
    service = get_gmail_service()

    # MVP: "deals inbox" is just messages with attachments in last 7 days
    query = "has:attachment newer_than:7d"
    messages = search_messages(service, query=query, max_results=1)

    if not messages:
        print("No matching messages found.")
        return

    for message in messages:
        await process_message(service, message)


if __name__ == "__main__":
    asyncio.run(main())
