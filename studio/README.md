# TheTechnoz Studio

A Streamlit workspace for preparing, reviewing and scheduling Facebook and Instagram image posts. A preview works without provider keys and cannot publish. Each signed-in user has a separate account list and post calendar.

## Run the preview

From the repository root:

```sh
python -m pip install -r studio/requirements.txt
python -m streamlit run studio/app.py
```

Open **Create post** to generate a portrait poster or upload a graphic. Save it as a draft, then open **Calendar** to preview it or record a revision instruction. Editing a queued post requires holding it for revision first. The poster template uses the headline, insight, takeaway and palette selected in the composer. Revision notes are stored for the editor.

## Enable account connections and publishing

Host the app and its worker together on a machine with a private persistent disk. Configure Streamlit OIDC sign-in in the host's Streamlit secrets with the host's `/oauth2callback` URL, a cookie secret, and your OIDC provider values. Register the dashboard's exact public URL (including its trailing slash) in the Meta, LinkedIn and Google OAuth applications. The social callback URL is separate from Streamlit's `/oauth2callback` sign-in URL. For the hosted pilot, use `https://thetechnozpublisher.streamlit.app/` for social OAuth. Google requires a Web application OAuth client for this callback. LinkedIn uses Sign In with LinkedIn using OpenID Connect and Share on LinkedIn. Meta requires Page and linked Instagram professional account access. For Facebook Login for Business, set a configuration ID for an appropriate Meta login configuration.

Set these server-side environment variables for both processes:

| Variable | Purpose |
| --- | --- |
| `STUDIO_DB` | Same absolute SQLite path on the private persistent disk for both processes |
| `STUDIO_TOKEN_KEY` | Persistent Fernet encryption key for connected social credentials |
| `META_APP_ID`, `META_APP_SECRET` | Meta app credentials |
| `META_GRAPH_VERSION` | Supported version in the format `v27.0` |
| `STUDIO_OAUTH_REDIRECT_URI` | Exact public dashboard URL registered with the social providers |
| `META_REDIRECT_URI` | Optional Meta-specific callback URL |
| `META_LOGIN_CONFIG_ID` | Optional Meta Business Login configuration |
| `LINKEDIN_CLIENT_ID`, `LINKEDIN_CLIENT_SECRET` | LinkedIn app credentials |
| `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET` | Google Web application OAuth credentials with YouTube Data API enabled |
| `STUDIO_SUPABASE_URL`, `STUDIO_SUPABASE_KEY` | Server-side Storage credentials for a dedicated Studio Supabase project |
| `STUDIO_MEDIA_BUCKET` | Studio's private JPEG media bucket |

Generate the Fernet key locally with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and enter it as a deployment secret. Configure the worker command below to run once a minute, with the same environment variables and working directory as the dashboard. A terminal showing the dashboard does not run the worker automatically.

```sh
python studio/backend.py
```

Each job is claimed in a SQLite transaction. The worker records the returned platform ID. An uncertain upload requires a platform check before recovery. If a worker is interrupted during publishing, the record stays in **Publishing** and requires inspection before a retry.

Live Meta authorization and publication require the host and provider settings above. This Studio runs independently of the existing TheTechnoz publishing jobs. LinkedIn profile and YouTube channel OAuth can be configured independently. Account discovery is supported for both, and Studio publishing is currently limited to Facebook and Instagram images. Video and automatic interpretation of revision instructions remain pending.
