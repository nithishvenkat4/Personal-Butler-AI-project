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

# Telegram bot import
import telegram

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

# ---------------- Telegram Class ----------------
class TelegramBot:
    def __init__(self, token, chat_id):
        self.bot = telegram.Bot(token=token)
        self.chat_id = chat_id

    async def send_message(self, text):
        try:
            await self.bot.send_message(chat_id=self.chat_id, text=text)
            print("✅ Message sent to Telegram.")
        except Exception as e:
            print(f"⚠️ Failed to send Telegram message: {e}")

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

        # Telegram bot setup
        # Your Telegram bot token and chat ID
        self.telegram_token = "8360056117:AAFiW0QgRYPMXSn001Fm84c0YiJvtkPnZ7A"
        self.telegram_chat_id = "1248667697"
        self.telegram_bot = None

        # Load saved data
        self.load_all()

        # Setup Google Calendar (if available)
        self.setup_google_calendar()

        # Daily reset check (clears daily notes and daily_log once per calendar day)
        self.reset_daily_if_needed()

        # Setup Telegram Bot if token and chat_id are provided
        if self.telegram_token and self.telegram_chat_id:
            try:
                self.telegram_bot = TelegramBot(self.telegram_token, self.telegram_chat_id)
                print("✅ Telegram bot configured.")
            except Exception as e:
                print(f"⚠️ Failed to configure Telegram bot: {e}")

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
    async def add_meal(self, meal_name: str, quantity: float = 1.0):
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
        # Send summary to Telegram after logging a meal
        if self.telegram_bot:
            await self.send_diet_summary_to_telegram()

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

    async def set_diet_goals(self, cal=None, protein=None, fiber=None):
        if cal is not None:
            self.diet_goals["calories"] = float(cal)
        if protein is not None:
            self.diet_goals["protein"] = float(protein)
        if fiber is not None:
            self.diet_goals["fiber"] = float(fiber)
        self.save_all()
        print("✅ Diet goals updated.")

    async def send_diet_summary_to_telegram(self):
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
        await self.telegram_bot.send_message(message)

    # ---------------- Finance ----------------
    async def add_transaction(self, amount: float, ttype: int, category: str = "General"):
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
            if self.telegram_bot:
                await self.telegram_bot.send_message(f"💰 A new credit of {amount} has been added under '{category}'.")
        else:
            print(f"✅ Debited {amount} under '{category}'.")
            if self.telegram_bot and amount > 5000:
                await self.telegram_bot.send_message(f"🚨 ALERT: A large debit of {amount} has been made under '{category}'.")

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


# ---------------- Menus (conversational) ----------------
async def notes_menu(agent: ButlerAgent):
    while True:
        print("\n--- Notes ---")
        print("1. Pin something (long-term)")
        print("2. Add today's note")
        print("3. Show notes")
        print("4. Delete a pinned note")
        print("5. Delete a daily note")
        print("6. Back")
        choice = input("Your choice: ").strip()
        if choice == "1":
            t = input("What do you want to pin? ")
            r = input("Set a reminder date? (YYYY-MM-DD or leave blank): ")
            agent.add_note_pinned(t, r)
        elif choice == "2":
            t = input("What's on your plan for today? ")
            agent.add_note_daily(t)
        elif choice == "3":
            agent.list_notes()
        elif choice == "4":
            if not agent.notes["pinned"]:
                print("No pinned notes to delete.")
                continue
            agent.list_notes()
            idx = input("Enter pinned note index to delete: ")
            try:
                agent.delete_note_pinned(int(idx))
            except Exception:
                print("Invalid index.")
        elif choice == "5":
            if not agent.notes["daily"]:
                print("No daily notes to delete.")
                continue
            agent.list_notes()
            idx = input("Enter daily note index to delete: ")
            try:
                agent.delete_note_daily(int(idx))
            except Exception:
                print("Invalid index.")
        elif choice == "6":
            break
        else:
            print("Invalid choice.")

async def events_menu(agent: ButlerAgent):
    while True:
        print("\n--- Events ---")
        print("1. Add event / meeting")
        print("2. Show upcoming events (next N)")
        print("3. Show today's events")
        print("4. Show events between dates")
        print("5. Delete an event")
        print("6. Back")
        choice = input("Your choice: ").strip()
        if choice == "1":
            name = input("Who/what is this event? ")
            date = input("When is it? (YYYY-MM-DD): ")
            if not parse_date(date):
                print("Invalid date format.")
                continue
            agent.add_event_calendar(name, date)
        elif choice == "2":
            n = input("How many upcoming events to list? (default 10): ")
            try:
                n = int(n)
            except:
                n = 10
            agent.list_upcoming_calendar(max_results=n)
        elif choice == "3":
            date = today_iso()
            agent.list_calendar_on_date(date)
        elif choice == "4":
            start = input("Start date (YYYY-MM-DD): ")
            end = input("End date (YYYY-MM-DD): ")
            s = parse_date(start)
            e = parse_date(end)
            if not s or not e:
                print("Invalid dates.")
                continue
            # We'll list events each day in the range
            cur = s
            while cur <= e:
                print(f"\nEvents on {cur.isoformat()}:")
                agent.list_calendar_on_date(cur.isoformat())
                cur += datetime.timedelta(days=1)
        elif choice == "5":
            # list upcoming and allow choose to delete
            events = agent.list_upcoming_calendar(max_results=50)
            if not events:
                continue
            idx = input("Enter index of event to delete (0 to cancel): ")
            try:
                idx_i = int(idx)
            except:
                print("Invalid input.")
                continue
            if 1 <= idx_i <= len(events):
                eid = events[idx_i - 1].get("id")
                agent.delete_calendar_event_by_id(eid)
            else:
                print("Invalid index.")
        elif choice == "6":
            break
        else:
            print("Invalid choice.")

async def diet_menu(agent: ButlerAgent):
    while True:
        print("\n--- Diet ---")
        print("1. What did you have? (log meal)")
        print("2. Show today's nutrition summary")
        print("3. Remove a meal from today")
        print("4. Set diet goals")
        print("5. Back")
        choice = input("Your choice: ").strip()
        if choice == "1":
            meals = input("What did you eat? (comma-separated if multiple) ").strip().lower()
            if not meals:
                print("Nothing entered.")
                continue
            for meal in meals.split(","):
                m = meal.strip()
                if not m:
                    continue
                qty = input(f"How many servings of '{m}'? (default 1) ").strip()
                try:
                    q = float(qty) if qty else 1.0
                except:
                    q = 1.0
                await agent.add_meal(m, q)
        elif choice == "2":
            agent.show_diet_summary()
        elif choice == "3":
            if not agent.daily_log:
                print("Nothing to remove.")
                continue
            print("Today's meals:")
            for i, (k, v) in enumerate(agent.daily_log.items(), 1):
                print(f"{i}. {k} — {v.get('quantity',0)} serving(s)")
            sel = input("Enter meal name to remove (exact): ").strip().lower()
            if sel:
                agent.remove_meal(sel)
        elif choice == "4":
            cal = input("New calorie target (kcal): ")
            protein = input("New protein target (g): ")
            fiber = input("New fiber target (g): ")
            await agent.set_diet_goals(cal=cal or None, protein=protein or None, fiber=fiber or None)
        elif choice == "5":
            break
        else:
            print("Invalid choice.")

async def finance_menu(agent: ButlerAgent):
    while True:
        print("\n--- Finance ---")
        print("1. Add a transaction (1=credit, 0=debit)")
        print("2. Show summary by date range")
        print("3. Show all-time summary")
        print("4. Show monthly summary")
        print("5. Show balance on a specific date")
        print("6. Back")
        choice = input("Your choice: ").strip()
        if choice == "1":
            amt = input("Amount: ").strip()
            try:
                amt_f = float(amt)
            except:
                print("Invalid amount.")
                continue
            t = input("Type: Credit(1) or Debit(0)? ").strip()
            if t not in ("1","0"):
                print("Enter 1 or 0.")
                continue
            ttype = int(t)
            if ttype == 0:
                # auto categorize small amounts if user wants quick categorize
                cat = input("Category (or leave blank to auto-categorize): ").strip()
                if not cat:
                    if amt_f < 1000:
                        cat = "Personal Spendings"
                    elif amt_f < 5000:
                        cat = "Salary Given"
                    elif amt_f < 20000:
                        cat = "Company Utilities"
                    else:
                        cat = "Recorded Statements"
            else:
                cat = input("Category / Description (optional): ").strip() or "Credit"
            await agent.add_transaction(amount=amt_f, ttype=ttype, category=cat)
        elif choice == "2":
            start = input("Start date (YYYY-MM-DD): ").strip()
            end = input("End date (YYYY-MM-DD): ").strip()
            agent.summary_by_range(start, end)
        elif choice == "3":
            agent.all_time_summary()
        elif choice == "4":
            agent.monthly_summary()
        elif choice == "5":
            date = input("Enter date (YYYY-MM-DD): ")
            agent.balance_on_date(date)
        elif choice == "6":
            break
        else:
            print("Invalid choice.")

# ---------------- Main ----------------
async def main():
    agent = ButlerAgent()
    # ensure daily reset called at startup
    agent.reset_daily_if_needed()

    while True:
        print("\n=== Butler Agent Main Menu ===")
        print("1. Notes")
        print("2. Events")
        print("3. Diet")
        print("4. Finance")
        print("5. Save & Exit")
        choice = input("What would you like to do? ").strip()
        if choice == "1":
            await notes_menu(agent)
        elif choice == "2":
            await events_menu(agent)
        elif choice == "3":
            await diet_menu(agent)
        elif choice == "4":
            await finance_menu(agent)
        elif choice == "5":
            agent.save_all()
            print("Saved. Goodbye! 👋")
            break
        else:
            print("Invalid choice.")

if __name__ == "__main__":
    asyncio.run(main())