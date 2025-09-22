from google.oauth2 import service_account
from googleapiclient.discovery import build

# ---------------- Google Calendar Setup ----------------
SCOPES = ['https://www.googleapis.com/auth/calendar']
SERVICE_ACCOUNT_FILE = 'butleragent-c82993c50050.json'  # your JSON key

credentials = service_account.Credentials.from_service_account_file(
    SERVICE_ACCOUNT_FILE, scopes=SCOPES
)

calendar_service = build('calendar', 'v3', credentials=credentials)

# ---------------- Create a New Calendar ----------------
new_calendar = {
    'summary': 'ButlerAgent Calendar',
    'timeZone': 'Asia/Kolkata'
}

created_calendar = calendar_service.calendars().insert(body=new_calendar).execute()
print("New calendar created. ID:", created_calendar['id'])
