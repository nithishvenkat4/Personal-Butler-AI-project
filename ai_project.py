# ai-project.py
# Butler Agent - Full Feature, Conversational UI
# Requirements: google-api-python-client, google-auth, google-auth-httplib2, google-auth-oauthlib, python-telegram-bot
# pip install google-api-python-client google-auth python-telegram-bot

import datetime
import json
import os
import sys
from typing import List, Dict, Any
import asyncio

# Google Calendar imports (optional: code works without calendar if no credentials)
try:
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
except Exception:
    service_account = None
    build = None

# ---------------- Utility functions ----------------
def load_json_file(path: str, fallback):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except Exception:
                return fallback
    return fallback

def save_json_file(path: str, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

def today_iso():
    return datetime.date.today().isoformat()

def parse_date(s: str):
    # expects YYYY-MM-DD
    try:
        return datetime.date.fromisoformat(s)
    except Exception:
        return None

# ---------------- Agent Class ----------------
class ButlerAgent:
    def __init__(self):
        # Files
        self.data_file = "butler_data.json"     # stores notes, transactions, last_reset_date
        self.daily_log_file = "daily_log.json"  # stores today's meals (persisted across sessions but cleared once/day)
        self.food_file = "food_data.json"       # food DB
        self.service_account_file = "butleragent-c82993c50050.json"  # Google service account key (optional)

        # In-memory structures
        self.notes = {"pinned": [], "daily": []}
        self.transactions: List[Dict[str, Any]] = []  # each txn: {amount, type, category, date}
        self.last_reset_date = None
        self.daily_log: Dict[str, Dict[str, Any]] = {}  # meal -> {quantity, calories, protein, fiber}
        self.food_data: Dict[str, Dict[str, float]] = {}
        self.calendar_service = None
        self.calendar_id = None
        self.diet_goals = {"calories": 2000.0, "protein": 75.0, "fiber": 30.0}

        # Load saved data
        self.load_all()

        # Setup Google Calendar (if available)
        self.setup_google_calendar()

        # Daily reset check (clears daily notes and daily_log once per calendar day)
        self.reset_daily_if_needed()

    # ---------------- Loading / Saving ----------------
    def load_all(self):
        data = load_json_file(self.data_file, {})
        # Updated to handle old string format for pinned notes
        notes = data.get("notes", {"pinned": [], "daily": []})
        self.notes["pinned"] = [n if isinstance(n, dict) else {"text": n, "reminder": None} for n in notes["pinned"]]
        self.notes["daily"] = notes["daily"]
        self.transactions = data.get("transactions", [])
        self.last_reset_date = data.get("last_reset_date")
        self.diet_goals = data.get("diet_goals", {"calories": 2000.0, "protein": 75.0, "fiber": 30.0})
        # load daily log
        self.daily_log = load_json_file(self.daily_log_file, {})
        # load food DB (if missing, create a small sample DB)
        self.food_data = load_json_file(self.food_file, {})
        if not self.food_data:
            # sample items (you can expand food_data.json)
            sample = {
                "idli": {"calories": 58, "protein": 2.0, "fiber": 1.0},
                "dosa": {"calories": 120, "protein": 3.0, "fiber": 1.5},
                "rice": {"calories": 200, "protein": 4.0, "fiber": 1.0},
                "roti": {"calories": 80, "protein": 3.0, "fiber": 2.0},
                "chicken curry": {"calories": 250, "protein": 20.0, "fiber": 1.0},
                "banana": {"calories": 90, "protein": 1.1, "fiber": 2.6}
            }
            self.food_data = sample
            save_json_file(self.food_file, self.food_data)
        print("✅ Data loaded.")

    def save_all(self):
        data = {
            "notes": self.notes,
            "transactions": self.transactions,
            "last_reset_date": self.last_reset_date,
            "diet_goals": self.diet_goals
        }
        save_json_file(self.data_file, data)
        save_json_file(self.daily_log_file, self.daily_log)

    # ---------------- Daily Reset ----------------
    def reset_daily_if_needed(self):
        today = today_iso()
        if self.last_reset_date != today:
            # clear daily notes and daily_log once per day
            self.notes["daily"] = []
            self.daily_log = {}
            self.last_reset_date = today
            self.save_all()
            print("🔁 Daily reset executed (daily notes & daily meal log cleared).")

    # ---------------- Notes ----------------
    def add_note_pinned(self, text: str, reminder_date: str = None):
        text = text.strip()
        if not text:
            print("⚠️ Empty note, nothing added.")
            return
        note = {"text": text}
        if reminder_date and parse_date(reminder_date):
            note["reminder"] = reminder_date
        self.notes["pinned"].append(note)
        self.save_all()
        print("📌 Pinned note added.")

    def add_note_daily(self, text: str):
        text = text.strip()
        if not text:
            print("⚠️ Empty note, nothing added.")
            return
        self.notes["daily"].append(text)
        self.save_all()
        print("🗓️ Daily note added.")

    def list_notes(self):
        print("\n--- Pinned Notes ---")
        today = today_iso()
        if self.notes["pinned"]:
            for i, n in enumerate(self.notes["pinned"], 1):
                if isinstance(n, str):
                    print(f"{i}. {n}")
                elif isinstance(n, dict):
                    reminder_text = ""
                    if n.get("reminder") == today:
                        reminder_text = " (DUE TODAY!)"
                    elif n.get("reminder"):
                        reminder_text = f" (Remind: {n.get('reminder')})"
                    print(f"{i}. {n.get('text')}{reminder_text}")
        else:
            print("No pinned notes.")

        print("\n--- Daily Notes ---")
        if self.notes["daily"]:
            for i, n in enumerate(self.notes["daily"], 1):
                print(f"{i}. {n}")
        else:
            print("No daily notes.")

    def delete_note_pinned(self, index: int):
        if 1 <= index <= len(self.notes["pinned"]):
            removed = self.notes["pinned"].pop(index - 1)
            self.save_all()
            print("Removed pinned note:", removed)
        else:
            print("⚠️ Invalid index.")

    def delete_note_daily(self, index: int):
        if 1 <= index <= len(self.notes["daily"]):
            removed = self.notes["daily"].pop(index - 1)
            self.save_all()
            print("Removed daily note:", removed)
        else:
            print("⚠️ Invalid index.")

    # ---------------- Google Calendar ----------------
    def setup_google_calendar(self):
        if not service_account or not build:
            print("⚠️ google libraries not available — Calendar features disabled.")
            return
        if not os.path.exists(self.service_account_file):
            print(f"⚠️ Service account key '{self.service_account_file}' not found — Calendar disabled.")
            return
        try:
            SCOPES = ['https://www.googleapis.com/auth/calendar']
            creds = service_account.Credentials.from_service_account_file(self.service_account_file, scopes=SCOPES)
            self.calendar_service = build('calendar', 'v3', credentials=creds)
            # default calendar id; you might set this to your calendar's id or created calendar
            # if you have a shared calendar id, set it here; otherwise, you'll need to provide it.
            # We will attempt to use the primary calendar of the service account if set.
            # Note: service accounts often can't write to a personal calendar unless shared & 'Make changes' permission.
            self.calendar_id = 'primary'  # user can change this to a specific calendar ID
            print("✅ Google Calendar configured (calendar_id='primary' by default).")
        except Exception as e:
            self.calendar_service = None
            print("⚠️ Failed to configure Google Calendar:", e)

    def add_event_calendar(self, summary: str, date_iso: str):
        if not self.calendar_service:
            print("⚠️ Calendar not configured.")
            return
        try:
            event_body = {
                'summary': summary,
                'start': {'date': date_iso},  # all-day event
                'end': {'date': (parse_date(date_iso) + datetime.timedelta(days=1)).isoformat()}
            }
            created = self.calendar_service.events().insert(calendarId=self.calendar_id, body=event_body).execute()
            print("📅 Event added to calendar:", created.get('summary'))
        except Exception as e:
            print("⚠️ Failed to add event:", e)

    def list_upcoming_calendar(self, max_results=20):
        if not self.calendar_service:
            print("⚠️ Calendar not configured.")
            return []
        now = datetime.datetime.utcnow().isoformat() + 'Z'
        try:
            events_result = self.calendar_service.events().list(
                calendarId=self.calendar_id,
                timeMin=now,
                maxResults=max_results,
                singleEvents=True,
                orderBy='startTime'
            ).execute()
            events = events_result.get('items', [])
            if not events:
                print("No upcoming events found.")
                return []
            for i, e in enumerate(events, 1):
                start = e['start'].get('dateTime', e['start'].get('date'))
                print(f"{i}. {start} — {e.get('summary','(no title)')}")
            return events
        except Exception as e:
            print("⚠️ Failed to list events:", e)
            return []

    def list_calendar_on_date(self, date_iso: str):
        if not self.calendar_service:
            print("⚠️ Calendar not configured.")
            return []
        dt_start = date_iso + "T00:00:00Z"
        dt_end = date_iso + "T23:59:59Z"
        try:
            events_result = self.calendar_service.events().list(
                calendarId=self.calendar_id,
                timeMin=dt_start,
                timeMax=dt_end,
                singleEvents=True,
                orderBy='startTime'
            ).execute()
            events = events_result.get('items', [])
            if not events:
                print("No events on", date_iso)
                return []
            for i, e in enumerate(events, 1):
                start = e['start'].get('dateTime', e['start'].get('date'))
                print(f"{i}. {start} — {e.get('summary','(no title)')}")
            return events
        except Exception as e:
            print("⚠️ Failed to search events:", e)
            return []

    def delete_calendar_event_by_id(self, event_id: str):
        if not self.calendar_service:
            print("⚠️ Calendar not configured.")
            return
        try:
            self.calendar_service.events().delete(calendarId=self.calendar_id, eventId=event_id).execute()
            print("🗑️ Event deleted.")
        except Exception as e:
            print("⚠️ Failed to delete event:", e)

    # ---------------- Diet ----------------
    def add_meal(self, meal_name: str, quantity: float = 1.0):
        key = meal_name.strip().lower()
        food = self.food_data.get(key)
        if not food:
            print(f"⚠️ '{meal_name}' not found in food DB. Add it to food_data.json or check spelling.")
            return
        entry = self.daily_log.get(key)
        if entry:
            entry["quantity"] += quantity
        else:
            self.daily_log[key] = {
                "quantity": quantity,
                "calories": food.get("calories", 0),
                "protein": food.get("protein", 0),
                "fiber": food.get("fiber", 0)
            }
        save_json_file(self.daily_log_file, self.daily_log)
        print(f"🍴 Logged {quantity} x {meal_name}.")

    def remove_meal(self, meal_name: str):
        key = meal_name.strip().lower()
        if key in self.daily_log:
            removed = self.daily_log.pop(key)
            save_json_file(self.daily_log_file, self.daily_log)
            print("Removed meal from today:", meal_name, removed)
        else:
            print("⚠️ Meal not found in today's log.")

    def show_diet_summary(self):
        if not self.daily_log:
            print("No meals logged today.")
            return
        total_cal = 0.0
        total_protein = 0.0
        total_fiber = 0.0
        print("\n--- Today's Meals ---")
        for k, v in self.daily_log.items():
            q = v.get("quantity", 0)
            c = v.get("calories", 0) * q
            p = v.get("protein", 0) * q
            f = v.get("fiber", 0) * q
            total_cal += c
            total_protein += p
            total_fiber += f
            print(f"- {k}: {q} serving(s) — {c} kcal, {p} g protein, {f} g fiber")

        print(f"\nTotal Calories: {total_cal} kcal")
        print(f"Total Protein: {total_protein} g")
        print(f"Total Fiber: {total_fiber} g")

        print("\nTargets:")
        target_cal = self.diet_goals.get("calories", 2000.0)
        target_protein = self.diet_goals.get("protein", 75.0)
        target_fiber = self.diet_goals.get("fiber", 30.0)
        print("Calories:", "✅" if total_cal >= target_cal else "❌")
        print("Protein:", "✅" if total_protein >= target_protein else "❌")
        print("Fiber:", "✅" if total_fiber >= target_fiber else "❌")

    def set_diet_goals(self, cal=None, protein=None, fiber=None):
        if cal is not None:
            self.diet_goals["calories"] = float(cal)
        if protein is not None:
            self.diet_goals["protein"] = float(protein)
        if fiber is not None:
            self.diet_goals["fiber"] = float(fiber)
        self.save_all()
        print("✅ Diet goals updated.")

    def send_diet_summary_to_telegram(self):
        if not self.daily_log:
            message = "No meals logged today."
        else:
            total_cal = 0.0
            total_protein = 0.0
            total_fiber = 0.0
            meal_list = []

            for k, v in self.daily_log.items():
                q = v.get("quantity", 0)
                c = v.get("calories", 0) * q
                p = v.get("protein", 0) * q
                f = v.get("fiber", 0) * q
                total_cal += c
                total_protein += p
                total_fiber += f
                meal_list.append(f"- {k}: {q} serving(s) — {c} kcal, {p} g protein, {f} g fiber")

            message = (
                "--- Today's Diet Summary ---\n"
                + "\n".join(meal_list)
                + f"\n\nTotal Calories: {total_cal} kcal\n"
                + f"Total Protein: {total_protein} g\n"
                + f"Total Fiber: {total_fiber} g\n"
            )
        return message

    # ---------------- Finance ----------------
    def add_transaction(self, amount: float, ttype: int, category: str = "General"):
        # ttype: 1 => credit, 0 => debit
        txn = {
            "amount": float(amount),
            "type": "credit" if ttype == 1 else "debit",
            "category": category,
            "date": today_iso()
        }
        self.transactions.append(txn)
        self.save_all()

        if ttype == 1:
            print(f"✅ Credited {amount} under '{category}'.")
        else:
            print(f"✅ Debited {amount} under '{category}'.")

    def summary_by_range(self, start_date: str, end_date: str):
        s = parse_date(start_date)
        e = parse_date(end_date)
        if not s or not e:
            print("⚠️ Invalid date(s). Use YYYY-MM-DD.")
            return
        total_credit = 0.0
        total_debit = 0.0
        category_wise = {}
        for txn in self.transactions:
            d = txn.get("date")
            if not d:
                continue
            td = parse_date(d)
            if not td:
                continue
            if s <= td <= e:
                if txn.get("type") == "credit":
                    total_credit += float(txn.get("amount", 0))
                else:
                    amt = float(txn.get("amount", 0))
                    total_debit += amt
                    cat = txn.get("category", "Other")
                    category_wise[cat] = category_wise.get(cat, 0) + amt
        balance = total_credit - total_debit
        print("\n--- Finance Summary (range) ---")
        print(f"Total Credit: {total_credit}")
        print(f"Total Debit: {total_debit}")
        print(f"Balance: {balance}")
        print("Debit by category:")
        for cat, val in category_wise.items():
            print(f"- {cat}: {val}")

    def all_time_summary(self):
        total_credit = sum(float(txn.get("amount", 0)) for txn in self.transactions if txn.get("type") == "credit")
        total_debit = sum(float(txn.get("amount", 0)) for txn in self.transactions if txn.get("type") == "debit")
        balance = total_credit - total_debit
        print("\n--- All-Time Finance ---")
        print(f"Total Credit: {total_credit}")
        print(f"Total Debit: {total_debit}")
        print(f"Balance: {balance}")

    def monthly_summary(self):
        today = datetime.date.today()
        start_date = today.replace(day=1).isoformat()
        end_date = (today.replace(month=today.month % 12 + 1, day=1) - datetime.timedelta(days=1)).isoformat()
        self.summary_by_range(start_date, end_date)

    def balance_on_date(self, date_iso: str):
        target_date = parse_date(date_iso)
        if not target_date:
            print("⚠️ Invalid date. Use YYYY-MM-DD.")
            return

        total_credit = 0.0
        total_debit = 0.0
        for txn in self.transactions:
            d = parse_date(txn.get("date"))
            if d and d <= target_date:
                if txn.get("type") == "credit":
                    total_credit += float(txn.get("amount", 0))
                else:
                    total_debit += float(txn.get("amount", 0))

        balance = total_credit - total_debit
        print(f"\n--- Balance up to {date_iso} ---")
        print(f"Total Credits: {total_credit}")
        print(f"Total Debits: {total_debit}")
        print(f"Cumulative Balance: {balance}")