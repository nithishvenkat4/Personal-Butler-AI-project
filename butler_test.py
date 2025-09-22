from google.oauth2 import service_account
from googleapiclient.discovery import build

SCOPES = ['https://www.googleapis.com/auth/calendar']
SERVICE_ACCOUNT_FILE = 'butleragent-c82993c50050.json'  # JSON key in same folder

credentials = service_account.Credentials.from_service_account_file(
    SERVICE_ACCOUNT_FILE, scopes=SCOPES
)

calendar_service = build('calendar', 'v3', credentials=credentials)

events_result = calendar_service.events().list(
    calendarId='nithishv4507@gmail.com',  # use your personal calendar ID
    maxResults=10).execute()

events = events_result.get('items', [])

if not events:
    print("No upcoming events found.")
else:
    for event in events:
        start = event['start'].get('dateTime', event['start'].get('date'))
        print(f"{start} - {event['summary']}")
