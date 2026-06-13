"""OAuth desktop flow for the Gmail API. Token is cached in data/token.json."""
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from . import config


def get_credentials() -> Credentials:
    creds = None
    if config.TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(
            str(config.TOKEN_FILE), config.GMAIL_SCOPES
        )
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        _save(creds)
    if not creds or not creds.valid:
        if not config.CREDENTIALS_FILE.exists():
            raise FileNotFoundError(
                f"Missing {config.CREDENTIALS_FILE}. Download an OAuth desktop-app "
                "client secret from Google Cloud Console and save it there. "
                "See README step 1."
            )
        flow = InstalledAppFlow.from_client_secrets_file(
            str(config.CREDENTIALS_FILE), config.GMAIL_SCOPES
        )
        creds = flow.run_local_server(port=0)
        _save(creds)
    return creds


def _save(creds: Credentials) -> None:
    config.TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    config.TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")


def gmail_service():
    """Build an authenticated Gmail API client."""
    return build("gmail", "v1", credentials=get_credentials(), cache_discovery=False)
