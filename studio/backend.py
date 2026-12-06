import argparse
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import requests
from cryptography.fernet import Fernet

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
  owner TEXT NOT NULL, platform TEXT NOT NULL, remote_id TEXT NOT NULL,
  name TEXT NOT NULL, encrypted_token BLOB NOT NULL,
  PRIMARY KEY (owner, platform, remote_id)
);
CREATE TABLE IF NOT EXISTS posts (
  id TEXT PRIMARY KEY, owner TEXT NOT NULL, platform TEXT NOT NULL,
  remote_id TEXT NOT NULL, title TEXT NOT NULL, caption TEXT NOT NULL,
  media BLOB NOT NULL, scheduled_at TEXT NOT NULL, status TEXT NOT NULL,
  feedback TEXT NOT NULL DEFAULT '', receipt TEXT, error TEXT
);
CREATE INDEX IF NOT EXISTS due_posts ON posts(status, scheduled_at);
CREATE TABLE IF NOT EXISTS oauth_states (
  state TEXT PRIMARY KEY, owner TEXT NOT NULL, expires INTEGER NOT NULL
);
"""

class DeliveryError(Exception):
    pass


@contextmanager
def database():
    path = Path(os.getenv("STUDIO_DB", "studio-data/studio.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path, timeout=15) as conn:
        conn.row_factory = sqlite3.Row
        conn.executescript(SCHEMA)
        yield conn


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def settings():
    keys = ("META_APP_ID", "META_APP_SECRET", "META_REDIRECT_URI", "META_GRAPH_VERSION", "META_LOGIN_CONFIG_ID",
            "STUDIO_TOKEN_KEY", "STUDIO_SUPABASE_URL", "STUDIO_SUPABASE_KEY", "STUDIO_MEDIA_BUCKET")
    return {key: os.getenv(key, "") for key in keys}


def api(method, url, **kwargs):
    response = requests.request(method, url, timeout=20, allow_redirects=False, **kwargs)
    if not 200 <= response.status_code < 300:
        raise DeliveryError(f"HTTP {response.status_code} from {requests.utils.urlparse(url).hostname}")
    return response


def graph(cfg, method, path, token=None, **kwargs):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    base = "https://graph.facebook.com/" + cfg["META_GRAPH_VERSION"]
    return api(method, f"{base}/{path}", headers=headers, **kwargs).json()


def discover_accounts(cfg, code):
    credentials = {"client_id": cfg["META_APP_ID"], "client_secret": cfg["META_APP_SECRET"]}
    oauth = graph(cfg, "GET", "oauth/access_token", params={
        **credentials, "redirect_uri": cfg["META_REDIRECT_URI"], "code": code,
    })
    extended = graph(cfg, "GET", "oauth/access_token", params={
        **credentials, "grant_type": "fb_exchange_token", "fb_exchange_token": oauth["access_token"],
    })
    user_token = extended["access_token"]
    params = {"fields": "id,name,access_token,tasks,instagram_business_account{id,username}", "limit": 100}
    while True:
        result = graph(cfg, "GET", "me/accounts", user_token, params=params)
        for page in result.get("data", []):
            if not page.get("access_token") or not {"CREATE_CONTENT", "MANAGE", "PROFILE_PLUS_CREATE_CONTENT", "PROFILE_PLUS_FULL_CONTROL"}.intersection(page.get("tasks") or []):
                continue
            yield ("facebook", page["id"], page["name"], page["access_token"])
            instagram = page.get("instagram_business_account")
            if instagram:
                yield ("instagram", instagram["id"], instagram.get("username", instagram["id"]), page["access_token"])
        paging = result.get("paging", {})
        cursor = paging.get("cursors", {}).get("after")
        if not paging.get("next") or not cursor or params.get("after") == cursor:
            return
        params["after"] = cursor


def claim():
    with database() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            """SELECT p.*,a.encrypted_token FROM posts p LEFT JOIN accounts a
               ON a.owner=p.owner AND a.platform=p.platform AND a.remote_id=p.remote_id
               WHERE p.status='Queued' AND p.scheduled_at<=?
               ORDER BY p.scheduled_at,p.id LIMIT 1""", (utc_now(),)
        ).fetchone()
        if row:
            conn.execute("UPDATE posts SET status='Publishing',error=NULL WHERE id=?", (row["id"],))
        return row


def signed_image(cfg, row):
    host = cfg["STUDIO_SUPABASE_URL"].rstrip("/")
    key = cfg["STUDIO_SUPABASE_KEY"]
    if not host.startswith("https://") or not key or not cfg["STUDIO_MEDIA_BUCKET"]:
        raise DeliveryError("Configure private Studio media storage for Instagram.")
    object_url = f'{cfg["STUDIO_MEDIA_BUCKET"]}/{row["id"]}.jpg'
    headers = {"apikey": key, "Authorization": f"Bearer {key}"}
    api("POST", f"{host}/storage/v1/object/{object_url}",
        headers={**headers, "Content-Type": "image/jpeg", "x-upsert": "true"}, data=row["media"])
    signed = api("POST", f"{host}/storage/v1/object/sign/{object_url}",
                 headers=headers, json={"expiresIn": 1800}).json()["signedURL"]
    if not signed.startswith("/object/sign/"):
        raise DeliveryError("Storage returned an invalid signed path.")
    return host + "/storage/v1" + signed


def publish(cfg, row, begin_publication):
    if not row["encrypted_token"]:
        raise DeliveryError("Reconnect this account before publishing.")
    token = Fernet(cfg["STUDIO_TOKEN_KEY"].encode()).decrypt(row["encrypted_token"]).decode()
    target = row["remote_id"]
    if row["platform"] == "facebook":
        begin_publication()
        result = graph(cfg, "POST", f"{target}/photos", token,
                       data={"caption": row["caption"], "published": "true"},
                       files={"source": ("poster.jpg", row["media"], "image/jpeg")})
        return result.get("post_id") or result.get("id")
    asset = signed_image(cfg, row)
    container = graph(cfg, "POST", f"{target}/media", token,
                      data={"caption": row["caption"], "image_url": asset})["id"]
    for _ in range(12):
        state = graph(cfg, "GET", container, token, params={"fields": "status_code"}).get("status_code")
        if state == "FINISHED":
            begin_publication()
            return graph(cfg, "POST", f"{target}/media_publish", token,
                         data={"creation_id": container}).get("id")
        if state in {"ERROR", "EXPIRED"}:
            raise DeliveryError("Instagram could not process this image.")
        time.sleep(5)
    raise DeliveryError("Instagram image processing timed out.")


def run():
    cfg = settings()
    for _ in range(10):
        row = claim()
        if row is None:
            break
        started = False
        receipt = error = None

        def begin_publication():
            nonlocal started
            started = True

        try:
            receipt = publish(cfg, row, begin_publication)
            if not receipt:
                raise DeliveryError("The platform did not return a publication ID.")
            status = "Published"
        except Exception as exc:
            status = "Check platform" if started else "Needs attention"
            error = str(exc) if isinstance(exc, DeliveryError) else "Publishing service could not complete the request."
        with database() as conn:
            conn.execute("UPDATE posts SET status=?,receipt=?,error=? WHERE id=? AND status='Publishing'",
                         (status, receipt, error, row["id"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Publish due Streamlit Studio posts.")
    parser.parse_args()
    run()
