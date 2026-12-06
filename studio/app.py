from datetime import datetime, time, timedelta, timezone
from io import BytesIO
from pathlib import Path
from secrets import token_urlsafe
from sys import path as python_path
from time import time as epoch
from uuid import uuid4
from zoneinfo import ZoneInfo

import streamlit as st
from cryptography.fernet import Fernet
from PIL import Image, ImageDraw, ImageFont

# Community Cloud launches the entrypoint as a script, so use an explicit package root.
project_root = str(Path(__file__).resolve().parents[1])
if project_root not in python_path:
    python_path.insert(0, project_root)

from studio.backend import (
    OAUTH_PROVIDERS, DeliveryError, authorization_url, authorized_accounts, database, oauth_configured, redirect_uri, settings, utc_now,
)

st.set_page_config(page_title="TheTechnoz Studio", page_icon="◈", layout="wide")
PKT = ZoneInfo("Asia/Karachi")
PLATFORMS = {"facebook": "Facebook", "instagram": "Instagram", "linkedin": "LinkedIn", "youtube": "YouTube"}
PUBLISHING_PLATFORMS = ("facebook", "instagram")
PALETTES = {
    "Ink and gold": ("#191C22", "#F9F4E8", "#E8AA62"),
    "Cream and charcoal": ("#F6EBDD", "#232427", "#84392E"),
    "Forest and mint": ("#132A25", "#E7F8ED", "#92E4B6"),
    "Plum and rose": ("#342438", "#FCEDF5", "#EEA2BF"),
}
ADVANCED_TOPICS = {
    "AI": ("When model routing pays off", "Compare cost per resolved request across easy and hard queries.",
           "Escalate by measured uncertainty, then track how often the expensive model changes the answer."),
    "Amazon PPC": ("The marginal ROAS test", "Compare incremental revenue and contribution after a bid increase.",
                   "Segment by placement and search intent before attributing changes to the bid."),
}

try:
    hosted_secrets = st.secrets.to_dict()
except FileNotFoundError:
    hosted_secrets = {}

auth_section = hosted_secrets.get("auth", {})
auth_configured = bool(auth_section)
cfg = settings()
# Read deployment settings directly so Streamlit's managed secrets are available
# even if they were saved in a section instead of exported to the process.
studio_section = hosted_secrets.get("studio", {})
for key in cfg:
    for section in (hosted_secrets, studio_section, auth_section):
        value = section.get(key)
        if isinstance(value, str) and value.strip():
            cfg[key] = value.strip()
            break

if auth_configured and not st.user.is_logged_in:
    st.title("TheTechnoz Studio")
    st.button("Sign in", on_click=st.login, type="primary")
    st.stop()

if auth_configured:
    identity = st.user.get("sub")
    if not identity:
        st.error("Your sign-in provider did not return an account ID.")
        st.stop()
    owner = f'{st.user.get("iss", "configured-oidc")}:{identity}'
else:
    owner = st.session_state.setdefault("preview_owner", f"preview:{uuid4()}")

if "code" in st.query_params or "error" in st.query_params:
    code, state = st.query_params.get("code"), st.query_params.get("state")
    st.query_params.clear()
    st.session_state["workspace_view"] = "Connected accounts"
    with database() as conn:
        authorized = conn.execute(
            """DELETE FROM social_connect_states WHERE state=? AND owner=? AND expires>?
               RETURNING provider,verifier""",
            (state, owner, int(epoch())),
        ).fetchone()
    if not auth_configured or authorized is None:
        st.warning("Studio could not match the return to your connection request. Use a fresh Connect link while signed into Studio.")
    elif not code:
        st.warning("The provider returned without granting access. Start again and accept the requested permissions.")
    elif authorized["provider"] in OAUTH_PROVIDERS:
        provider = authorized["provider"]
        name = OAUTH_PROVIDERS[provider][2]
        try:
            if not oauth_configured(cfg, provider):
                raise ValueError("Connection configuration is incomplete.")
            encryption = Fernet(cfg["STUDIO_TOKEN_KEY"].encode())
            accounts = {
                (platform, account): (label, encryption.encrypt(token.encode()))
                for platform, account, label, token in authorized_accounts(cfg, provider, code, authorized["verifier"])
            }
            if accounts:
                st.session_state["account_discovery"] = (owner, int(epoch()) + 600, accounts)
            else:
                st.session_state.pop("account_discovery", None)
                st.warning(f"{name} returned no eligible accounts.")
        except DeliveryError as failure:
            st.session_state.pop("account_discovery", None)
            st.error(f"{name} connection failed. {failure}")
        except Exception:
            st.session_state.pop("account_discovery", None)
            st.error(f"{name} connection could not be completed. Check the OAuth configuration and try again.")

with st.sidebar:
    st.title("TheTechnoz Studio")
    if auth_configured:
        st.caption(st.user.get("name", "Your workspace"))
        st.button("Sign out", on_click=st.logout)
    else:
        st.caption("Preview workspace · live connections disabled")
    section = st.radio("Workspace", ("Calendar", "Create post", "Connected accounts"), key="workspace_view", label_visibility="collapsed")

def jpeg(data):
    Image.MAX_IMAGE_PIXELS = 24_000_000
    with Image.open(BytesIO(data)) as img:
        img.thumbnail((1440, 1800))
        out = BytesIO()
        img.convert("RGB").save(out, "JPEG", quality=90)
    return out.getvalue()


def poster(title, insight, takeaway, palette):
    bg, fg, accent = PALETTES[palette]
    image = Image.new("RGB", (1080, 1350), bg)
    draw = ImageDraw.Draw(image)
    draw.rectangle((78, 87, 170, 94), fill=accent)
    small = ImageFont.truetype("DejaVuSans.ttf", 26)
    draw.text((78, 112), "THETECHNOZ SOLUTIONS", font=small, fill=accent)

    def paragraph(text, y, size, color, bold=False):
        font = ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", size)
        lines = []
        line = ""
        for word in text.split():
            needs_break = line and draw.textlength(f"{line} {word}", font=font) > 924
            if needs_break:
                lines.append(line)
                line = ""
            line = f"{line} {word}".strip()
        lines.append(line)
        if any(draw.textlength(line, font=font) > 924 for line in lines):
            raise ValueError("Use shorter words in the poster.")
        height = len(lines) * int(size * 1.28)
        if y + height > 1190:
            raise ValueError("Shorten the poster copy or use an uploaded design.")
        for line in lines:
            draw.text((78, y), line, font=font, fill=color)
            y += int(size * 1.28)
        return y

    y = paragraph(title, 242, 73, fg, bold=True)
    y = paragraph(insight, y + 75, 44, fg)
    draw.line((78, y + 75, 1002, y + 75), fill=accent, width=4)
    paragraph(takeaway, y + 126, 38, accent)
    out = BytesIO()
    image.save(out, "JPEG", quality=93)
    return out.getvalue()


def targets():
    with database() as conn:
        return conn.execute("SELECT platform,remote_id,name FROM accounts WHERE owner=? ORDER BY platform,name",
                            (owner,)).fetchall()


if section == "Connected accounts":
    st.title("Connected accounts")
    st.write("Sign in with each provider, then choose which accounts to add.")
    existing = targets()
    provider_accounts = {"meta": {"facebook", "instagram"}, "linkedin": {"linkedin"}, "youtube": {"youtube"}}
    for provider, column in zip(OAUTH_PROVIDERS, st.columns(3)):
        name = OAUTH_PROVIDERS[provider][2]
        ready = auth_configured and oauth_configured(cfg, provider)
        count = sum(row["platform"] in provider_accounts[provider] for row in existing)
        with column:
            st.subheader(name)
            st.caption(f"{count} connected" if count else "Ready to connect" if ready else "Setup required")
            if ready:
                state, verifier = token_urlsafe(32), token_urlsafe(64)
                now = int(epoch())
                with database() as conn:
                    conn.execute("DELETE FROM social_connect_states WHERE expires<=?", (now,))
                    conn.execute("INSERT INTO social_connect_states VALUES (?,?,?,?,?)",
                                 (state, owner, now + 900, provider, verifier))
                st.link_button(f"Connect {name}", authorization_url(cfg, provider, state, verifier), type="primary")
            else:
                st.button(f"Connect {name}", disabled=True, key=f"connect-{provider}")
                if auth_configured:
                    missing = [key for key in (*OAUTH_PROVIDERS[provider][:2], "STUDIO_TOKEN_KEY") if not cfg[key]]
                    if not redirect_uri(cfg, provider).startswith("https://"):
                        missing.append("STUDIO_OAUTH_REDIRECT_URI (HTTPS)")
                    if provider == "meta" and not cfg["META_GRAPH_VERSION"]:
                        missing.append("META_GRAPH_VERSION")
                    if missing:
                        st.caption("Required settings: " + ", ".join(missing))

    pending = st.session_state.get("account_discovery")
    if auth_configured and pending and pending[0] == owner and pending[1] > int(epoch()):
        discovered = pending[2]
        selection = st.multiselect(
            "Accounts to connect", list(discovered),
            format_func=lambda key: f"{PLATFORMS[key[0]]} · {discovered[key][0]}",
        )
        if st.button("Connect selected accounts", disabled=not selection):
            with database() as conn:
                conn.executemany(
                    """INSERT INTO accounts VALUES (?,?,?,?,?) ON CONFLICT(owner,platform,remote_id)
                       DO UPDATE SET name=excluded.name,encrypted_token=excluded.encrypted_token""",
                    [(owner, platform, account, *discovered[platform, account])
                     for platform, account in selection],
                )
            st.session_state.pop("account_discovery", None)
            st.rerun()
    elif pending:
        st.session_state.pop("account_discovery", None)

    for row in existing:
        platform, remote_id, name = row
        left, right = st.columns([3, 1])
        left.write(f"**{name}** · {PLATFORMS[platform]}")
        if platform not in PUBLISHING_PLATFORMS:
            left.caption("Account connected · scheduling support pending")
        if right.button("Disconnect", key=f"disconnect-{platform}-{remote_id}"):
            with database() as conn:
                conn.execute("BEGIN IMMEDIATE")
                busy = conn.execute(
                    """SELECT 1 FROM posts WHERE owner=? AND platform=? AND remote_id=? AND status='Publishing'""",
                    (owner, platform, remote_id),
                ).fetchone()
                if busy:
                    st.warning("Wait for the current upload to finish before disconnecting.")
                else:
                    conn.execute("DELETE FROM accounts WHERE owner=? AND platform=? AND remote_id=?",
                                 (owner, platform, remote_id))
                    conn.execute("""UPDATE posts SET status='Draft' WHERE owner=? AND platform=?
                                    AND remote_id=? AND status='Queued'""", (owner, platform, remote_id))
            if not busy:
                st.rerun()

elif section == "Create post":
    st.title("Create post")
    item = st.session_state.get("editing")
    category = st.radio("Editorial direction", ("AI", "Amazon PPC"), horizontal=True)
    template = ADVANCED_TOPICS[category]
    accounts = {(row["platform"], row["remote_id"]): row["name"] for row in targets()
                if row["platform"] in PUBLISHING_PLATFORMS}
    choices = list(accounts) or [(platform, "") for platform in PUBLISHING_PLATFORMS]
    previous = (item["platform"], item["remote_id"]) if item else None
    if previous and previous not in choices:
        choices.append(previous)

    def destination_label(key):
        return f"{PLATFORMS[key[0]]} · {accounts[key]}" if key in accounts else f"{PLATFORMS[key[0]]} preview"

    if item:
        destinations = [st.selectbox("Destination", choices, index=choices.index(previous), format_func=destination_label)]
    else:
        destinations = st.multiselect("Destinations", choices, default=choices[:2], format_func=destination_label)
    if item and item["feedback"]:
        st.info(item["feedback"])
    with st.form(f'composer-{category}-{item["id"] if item else "new"}'):
        title = st.text_input("Headline", value=item["title"] if item else template[0], max_chars=80)
        caption = st.text_area("Caption", value=item["caption"] if item else "\n\n".join(template[1:]), max_chars=2200)
        overrides = {}
        for platform, account in destinations:
            overrides[(platform, account)] = st.text_area(
                f"{destination_label((platform, account))} caption override",
                placeholder="Leave blank to use the shared caption", max_chars=2200,
                key=f"override-{item['id'] if item else 'new'}-{platform}-{account}",
            )
        upload = st.file_uploader("Upload an image", type=["png", "jpg", "jpeg"])
        insight = st.text_input("Poster insight", template[1], max_chars=130)
        takeaway = st.text_input("Poster takeaway", template[2], max_chars=140)
        palette = st.selectbox("Palette", list(PALETTES))
        existing_time = datetime.fromisoformat(item["scheduled_at"]).astimezone(PKT) if item else None
        default_day = existing_time.date() if existing_time else datetime.now(PKT).date()
        default_clock = existing_time.time() if existing_time else time(19, 0)
        day = st.date_input("Publish date", value=default_day)
        clock = st.time_input("Publish time (Pakistan)", value=default_clock)
        redraw = st.checkbox("Generate a new poster", value=not item)
        save = st.form_submit_button("Save draft and preview", type="primary")
    if save:
        try:
            if not destinations:
                raise ValueError("Choose at least one destination.")
            if not title.strip() or not caption.strip():
                raise ValueError("Enter the headline and caption.")
            if upload and upload.size > 12 * 1024 * 1024:
                raise ValueError("Upload an image under 12 MB.")
            if upload:
                picture = jpeg(upload.getvalue())
            elif item and not redraw:
                picture = item["media"]
            else:
                picture = poster(title, insight, takeaway, palette)
            due = datetime.combine(day, clock, PKT).astimezone(timezone.utc).isoformat(timespec="seconds")
            with database() as conn:
                if item:
                    result = conn.execute(
                        """UPDATE posts SET platform=?,remote_id=?,title=?,caption=?,media=?,scheduled_at=?
                           WHERE id=? AND owner=? AND status='Draft'""",
                        (*destinations[0], title, overrides[destinations[0]].strip() or caption, picture, due, item["id"], owner),
                    )
                    if result.rowcount != 1:
                        raise ValueError("This draft has changed. Reopen it from the calendar.")
                else:
                    conn.executemany(
                        """INSERT INTO posts(id,owner,platform,remote_id,title,caption,media,scheduled_at,status)
                           VALUES(?,?,?,?,?,?,?,?,'Draft')""",
                        [
                            (str(uuid4()), owner, *destination, title,
                             overrides[destination].strip() or caption, picture, due)
                            for destination in destinations
                        ],
                    )
            st.session_state["editing"] = None
            st.success(f"Saved {len(destinations)} draft(s). Approve their publishing times from Calendar.")
            previews = [(destination, overrides[destination].strip() or caption) for destination in destinations]
            for offset in range(0, len(previews), 2):
                batch = previews[offset:offset + 2]
                for column, (destination, destination_caption) in zip(st.columns(len(batch)), batch):
                    with column:
                        st.markdown(f"**{destination_label(destination)}**")
                        st.image(picture, width=240)
                        st.write(destination_caption)
        except (ValueError, OSError) as error:
            st.error(str(error))

else:
    st.title("Publishing calendar")
    today = datetime.now(PKT).date()
    start = st.date_input("Week starting", value=today - timedelta(days=today.weekday()))
    channel_filter, status_filter = st.columns(2)
    channels = channel_filter.multiselect("Platforms", list(PLATFORMS), default=list(PLATFORMS), format_func=PLATFORMS.get)
    statuses = ("Draft", "Queued", "Publishing", "Published", "Needs attention", "Check platform")
    selected_statuses = status_filter.multiselect("Status", statuses, default=statuses)

    until = start + timedelta(days=7)
    bounds = tuple(datetime.combine(day, time.min, PKT).astimezone(timezone.utc).isoformat(timespec="seconds")
                   for day in (start, until))
    with database() as conn:
        rows = conn.execute(
            "SELECT * FROM posts WHERE owner=? AND scheduled_at>=? AND scheduled_at<? ORDER BY scheduled_at",
            (owner, *bounds),
        ).fetchall()
    st.caption(f"{start:%d %b} – {until - timedelta(days=1):%d %b} · Pakistan time")
    metric_columns = st.columns(4)
    for column, label, states in zip(metric_columns, ("Drafts", "Scheduled", "Published", "Needs attention"),
                                     ({"Draft"}, {"Queued", "Publishing"}, {"Published"}, {"Needs attention", "Check platform"})):
        column.metric(label, sum(row["status"] in states for row in rows))
    visible = [row for row in rows if row["platform"] in channels and row["status"] in selected_statuses]
    week_columns = st.columns(7)
    for index, column in enumerate(week_columns):
        day = start + timedelta(days=index)
        with column:
            st.markdown(f"**{day:%a %d}**")
            for entry in visible:
                due = datetime.fromisoformat(entry["scheduled_at"]).astimezone(PKT)
                if due.date() == day:
                    st.caption(f"{due:%I:%M %p} · {PLATFORMS[entry['platform']]}")
                    st.text(entry["title"])
    if not visible:
        st.info("No posts match this week and these filters.")
    else:
        posts_by_id = {row["id"]: row for row in visible}
        def describe(post_id):
            entry = posts_by_id[post_id]
            due = datetime.fromisoformat(entry["scheduled_at"]).astimezone(PKT)
            return f"{due:%a %d, %I:%M %p} · {PLATFORMS[entry['platform']]} · {entry['title']}"

        open_id = st.selectbox("Open post", list(posts_by_id), format_func=describe)
        row = posts_by_id[open_id]
        due = datetime.fromisoformat(row["scheduled_at"]).astimezone(PKT)
        post_id = row["id"]
        with st.expander(f"{due:%a %d %b, %I:%M %p} · {PLATFORMS[row['platform']]} · {row['title']} · {row['status']}"):
            left, right = st.columns([1, 2])
            left.image(row["media"], width=270)
            right.write(row["caption"])
            if row["receipt"]:
                right.code(row["receipt"])
            if row["error"]:
                right.warning(row["error"])
            if row["status"] == "Draft":
                if right.button("Edit draft", key=f"edit-{post_id}"):
                    st.session_state["editing"] = dict(row)
                    st.info("Open Create post to continue editing this draft.")
                if right.button("Approve and schedule", key=f"approve-{post_id}", type="primary"):
                    with database() as conn:
                        result = conn.execute(
                            """UPDATE posts SET status='Queued' WHERE id=? AND owner=? AND status='Draft'
                               AND scheduled_at>=? AND EXISTS (SELECT 1 FROM accounts a WHERE a.owner=posts.owner
                               AND a.platform=posts.platform AND a.remote_id=posts.remote_id)""",
                            (post_id, owner, utc_now()),
                        )
                    if result.rowcount:
                        st.rerun()
                    st.warning("Connect a publishing account and choose a future time to approve this draft.")
            if row["status"] in {"Draft", "Queued", "Needs attention"}:
                with right.form(f"feedback-{post_id}"):
                    feedback = st.text_area("Revision instruction", value=row["feedback"],
                                            placeholder="Use an advanced PPC example with a cream and charcoal palette.")
                    if st.form_submit_button("Hold for revision"):
                        with database() as conn:
                            result = conn.execute(
                                """UPDATE posts SET status='Draft',feedback=?,error=NULL WHERE id=? AND owner=?
                                   AND status IN ('Draft','Queued','Needs attention')""",
                                (feedback.strip(), post_id, owner),
                            )
                        if result.rowcount:
                            st.rerun()
                        st.warning("The post has already been claimed. Check its publishing status.")
