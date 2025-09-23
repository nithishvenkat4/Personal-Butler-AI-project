import logging
import asyncio
from typing import Dict
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from datetime import date

# Import your existing ButlerAgent class
from ai_project import ButlerAgent

# Set up logging for the bot
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

# Replace with your actual bot token and chat ID
TOKEN = "8360056117:AAFiW0QgRYPMXSn001Fm84c0YiJvtkPnZ7A"
CHAT_ID = "1248667697"

# --- Shared Utilities and Handlers ---
async def post_init(application: Application) -> None:
    application.bot_data["butler_agent"] = ButlerAgent()
    print("✅ ButlerAgent configured.")

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_html(
        f"Hi {update.effective_user.mention_html()}! I am your Butler Agent. Use /menu to get started."
    )

async def menu_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = [
        ["Notes", "Diet"],
        ["Finance", "Events"],
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    await update.message.reply_text("Please choose a category:", reply_markup=reply_markup)

# --- Sub-menu Handlers ---
async def notes_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = [
        ["Add Note", "Show Notes"],
        ["Back"]
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    await update.message.reply_text("Notes Menu. What would you like to do?", reply_markup=reply_markup)

async def diet_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = [
        ["Add Meal", "Show Diet Summary"],
        ["Set Goals", "Back"]
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    await update.message.reply_text("Diet Menu. What would you like to do?", reply_markup=reply_markup)

async def finance_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = [
        ["Add Transaction", "Show Monthly Summary"],
        ["Show All-Time Summary", "Back"]
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    await update.message.reply_text("Finance Menu. What would you like to do?", reply_markup=reply_markup)

async def events_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = [
        ["Add Event", "List Upcoming Events"],
        ["List Today's Events", "Back"]
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    await update.message.reply_text("Events Menu. What would you like to do?", reply_markup=reply_markup)

# --- Action Handlers ---
async def handle_actions(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = update.message.text
    butler_agent = context.application.bot_data["butler_agent"]
    
    if text == "Back":
        return await menu_command(update, context)
        
    # Notes actions
    elif text == "Add Note":
        await update.message.reply_text("What's the note? Example: `My new note`")
    elif text == "Show Notes":
        butler_agent.list_notes()
        await update.message.reply_text("Notes summary printed to console.")
        
    # Diet actions
    elif text == "Add Meal":
        await update.message.reply_text("What meal and quantity? Example: `/addmeal idli 4`")
    elif text == "Show Diet Summary":
        summary = butler_agent.send_diet_summary_to_telegram()
        await update.message.reply_text(summary)
    elif text == "Set Goals":
        await update.message.reply_text("Set goals as: `/setgoals 2200 80 35`")

    # Finance actions
    elif text == "Add Transaction":
        await update.message.reply_text("Enter txn: `/addtxn <amount> <type> <category>`")
    elif text == "Show Monthly Summary":
        butler_agent.monthly_summary()
        await update.message.reply_text("Monthly summary printed to console.")
    elif text == "Show All-Time Summary":
        butler_agent.all_time_summary()
        await update.message.reply_text("All-time summary printed to console.")

    # Events actions
    elif text == "Add Event":
        await update.message.reply_text("Enter event details: `/addevent 'Team Meeting' 2025-09-25`")
    elif text == "List Upcoming Events":
        butler_agent.list_upcoming_calendar()
        await update.message.reply_text("Upcoming events printed to console.")
    elif text == "List Today's Events":
        today_iso = date.today().isoformat()
        butler_agent.list_calendar_on_date(today_iso)
        await update.message.reply_text("Today's events printed to console.")
    else:
        await update.message.reply_text("I didn't understand that command. Please use the menu.")


def main() -> None:
    application = Application.builder().token(TOKEN).post_init(post_init).build()

    # --- Top-level menu handlers ---
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("menu", menu_command))
    
    # --- Sub-menu category handlers ---
    application.add_handler(MessageHandler(filters.Regex("^Notes$"), notes_handler))
    application.add_handler(MessageHandler(filters.Regex("^Diet$"), diet_handler))
    application.add_handler(MessageHandler(filters.Regex("^Finance$"), finance_handler))
    application.add_handler(MessageHandler(filters.Regex("^Events$"), events_handler))
    
    # --- Direct command and action handlers ---
    application.add_handler(MessageHandler(filters.Regex("^Back$"), menu_command))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_actions))
    
    application.run_polling(allowed_updates=Update.ALL_TYPES)


# --- Remaining Handlers (one-off commands) ---
async def add_meal_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("Please provide a meal name and quantity. Example: /addmeal idli 4")
        return
    
    meal_name = context.args[0].lower()
    try:
        quantity = float(context.args[1]) if len(context.args) > 1 else 1.0
    except (IndexError, ValueError):
        quantity = 1.0
    
    butler_agent = context.application.bot_data["butler_agent"]
    butler_agent.add_meal(meal_name, quantity)
    
    summary = butler_agent.send_diet_summary_to_telegram()
    await update.message.reply_text(f"🍴 Logged {quantity} x {meal_name}. Here's your updated summary:\n{summary}")

async def set_goals_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) < 3:
        await update.message.reply_text("Please provide new goals. Example: /setgoals 2200 80 35")
        return
    
    butler_agent = context.application.bot_data["butler_agent"]
    calories = float(context.args[0])
    protein = float(context.args[1])
    fiber = float(context.args[2])
    
    butler_agent.set_diet_goals(calories, protein, fiber)
    await update.message.reply_text("✅ Diet goals updated successfully.")

async def add_transaction_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) < 3:
        await update.message.reply_text("Please provide all details. Example: /addtxn <amount> <type> <category>")
        return
    
    amount = float(context.args[0])
    ttype = int(context.args[1])
    category = context.args[2]
    
    butler_agent = context.application.bot_data["butler_agent"]
    butler_agent.add_transaction(amount, ttype, category)
    await update.message.reply_text(f"Transaction of {amount} logged successfully.")

async def add_event_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) < 2:
        await update.message.reply_text("Please provide a summary and a date. Example: /addevent 'Team Meeting' 2025-09-25")
        return
    
    summary = context.args[0]
    date_iso = context.args[1]
    
    butler_agent = context.application.bot_data["butler_agent"]
    butler_agent.add_event_calendar(summary, date_iso)
    await update.message.reply_text(f"📅 Event '{summary}' added to calendar.")


if __name__ == "__main__":
    asyncio.run(main())