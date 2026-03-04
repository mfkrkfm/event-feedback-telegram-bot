import os
import requests
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
    ConversationHandler,
)

load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
BACKEND_URL = os.getenv("BACKEND_URL")

subscribers = set()
last_event_id = 0

CREATE_EVENT_TITLE, CREATE_EVENT_DESC = range(2)
FEEDBACK_TITLE, FEEDBACK_DESC = range(2)

def main_menu_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📅 View Events", callback_data="events")],
        [InlineKeyboardButton("➕ Create Event", callback_data="create_event")],
        [InlineKeyboardButton("🔔 Subscribe", callback_data="subscribe")],
        [InlineKeyboardButton("🔕 Unsubscribe", callback_data="unsubscribe")]
    ])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 *Welcome to EventSync Bot*",
        reply_markup=main_menu_keyboard(),
        parse_mode="Markdown"
    )

async def events_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    try:
        events = requests.get(f"{BACKEND_URL}/events").json()
        if not events:
            await query.message.reply_text("No events found.", reply_markup=main_menu_keyboard())
            return
        keyboard = [
            [InlineKeyboardButton(e["title"], callback_data=f"event:{e['id']}")]
            for e in events
        ]
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="back")])
        await query.message.reply_text(
            "📅 Select an event:", reply_markup=InlineKeyboardMarkup(keyboard)
        )
    except Exception as e:
        await query.message.reply_text(f"Error fetching events: {e}", reply_markup=main_menu_keyboard())

async def event_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    event_id = query.data.split(":")[1]
    context.user_data["event_id"] = event_id

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("📝 Leave Feedback", callback_data=f"feedback:{event_id}")],
        [InlineKeyboardButton("📊 View Summary", callback_data=f"summary:{event_id}")],
        [InlineKeyboardButton("💬 View Feedback", callback_data=f"read_feedback:{event_id}")],
        [InlineKeyboardButton("⬅️ Back", callback_data="back")]
    ])
    await query.message.reply_text(
        f"🎉 You selected *Event ID {event_id}*. Choose an action:",
        reply_markup=keyboard,
        parse_mode="Markdown"
    )

async def read_feedback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    event_id = query.data.split(":")[1]

    try:
        response = requests.get(f"{BACKEND_URL}/events/{event_id}/feedback")
        response.raise_for_status()
        feedbacks = response.json()

        if not feedbacks:
            await query.message.reply_text("💬 No feedback yet for this event.")
            return

        message = "💬 Feedback for this event:\n\n"
        for fb in feedbacks:
            message += f"• *{fb['title']}* ({fb['sentiment']})\n  {fb['description']}\n\n"

        await query.message.reply_text(message, parse_mode="Markdown")
    except Exception as e:
        await query.message.reply_text(f"Error fetching feedback: {e}")

async def create_event_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query:
        await query.answer()
    await (query.message if query else update.message).reply_text("📝 Enter event title:")
    return CREATE_EVENT_TITLE

async def create_event_title(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["title"] = update.message.text
    await update.message.reply_text("📝 Enter event description:")
    return CREATE_EVENT_DESC

async def create_event_desc(update: Update, context: ContextTypes.DEFAULT_TYPE):
    payload = {"title": context.user_data["title"], "description": update.message.text}
    requests.post(f"{BACKEND_URL}/events", json=payload)
    await update.message.reply_text(
        "✅ Event created successfully!", reply_markup=main_menu_keyboard()
    )
    return ConversationHandler.END

FEEDBACK_TITLE, FEEDBACK_DESC = range(2)

async def feedback_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    event_id = query.data.split(":")[1]
    context.user_data["event_id"] = event_id
    await query.message.reply_text("📝 Enter feedback title:")
    return FEEDBACK_TITLE

async def feedback_title(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["title"] = update.message.text
    await update.message.reply_text("📝 Enter feedback description:")
    return FEEDBACK_DESC

async def feedback_desc(update: Update, context: ContextTypes.DEFAULT_TYPE):
    payload = {
        "title": context.user_data["title"],
        "description": update.message.text
    }
    event_id = context.user_data["event_id"]
    response = requests.post(f"{BACKEND_URL}/events/{event_id}/feedback", json=payload).json()
    await update.message.reply_text(
        f"✅ Feedback submitted!\nSentiment: *{response.get('sentiment', 'UNKNOWN')}*",
        parse_mode="Markdown",
        reply_markup=main_menu_keyboard()
    )
    return ConversationHandler.END
async def summary_event(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    event_id = query.data.split(":")[1]
    summary = requests.get(f"{BACKEND_URL}/events/{event_id}/summary").json()
    await query.message.reply_text(
        f"📊 *Event Summary*\n\n"
        f"Total: {summary['totalFeedback']}\n"
        f"Positive: {summary['positive']}\n"
        f"Neutral: {summary['neutral']}\n"
        f"Negative: {summary['negative']}",
        parse_mode="Markdown",
        reply_markup=main_menu_keyboard()
    )

async def subscribe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    subscribers.add(update.callback_query.message.chat_id)
    await update.callback_query.message.reply_text("🔔 Subscribed!", reply_markup=main_menu_keyboard())

async def unsubscribe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    subscribers.discard(update.callback_query.message.chat_id)
    await update.callback_query.message.reply_text("🔕 Unsubscribed!", reply_markup=main_menu_keyboard())

async def back_to_main(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data.clear()
    await query.message.reply_text(
        "👋 *Welcome back to the main menu*",
        reply_markup=main_menu_keyboard(),
        parse_mode="Markdown"
    )
    return ConversationHandler.END

async def check_new_events(context: ContextTypes.DEFAULT_TYPE):
    global last_event_id
    try:
        events = requests.get(f"{BACKEND_URL}/events").json()
        if not events:
            return
        events.sort(key=lambda e: e["id"])
        if last_event_id == 0:
            last_event_id = events[-1]["id"]
            return
        new_events = [e for e in events if e["id"] > last_event_id]
        for event in new_events:
            keyboard = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("📝 Leave Feedback", callback_data=f"feedback:{event['id']}"),
                    InlineKeyboardButton("📊 View Summary", callback_data=f"summary:{event['id']}")
                ]
            ])
            for chat_id in subscribers:
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=f"📢 *New Event Created!*\n\n🎉 *{event['title']}*\n📝 {event['description']}",
                    parse_mode="Markdown",
                    reply_markup=keyboard
                )
        last_event_id = events[-1]["id"]
    except Exception as e:
        print(f"Error checking new events: {e}")

app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
app.add_handler(MessageHandler(filters.COMMAND & filters.Regex("^/start$"), start))
app.add_handler(CallbackQueryHandler(events_menu, pattern="^events$"))
app.add_handler(CallbackQueryHandler(event_selected, pattern="^event:"))
app.add_handler(ConversationHandler(
    entry_points=[CallbackQueryHandler(create_event_start, pattern="^create_event$")],
    states={
        CREATE_EVENT_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, create_event_title)],
        CREATE_EVENT_DESC: [MessageHandler(filters.TEXT & ~filters.COMMAND, create_event_desc)],
    },
    fallbacks=[],
))
app.add_handler(ConversationHandler(
    entry_points=[CallbackQueryHandler(feedback_start, pattern="^feedback:")],
    states={
        FEEDBACK_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, feedback_title)],
        FEEDBACK_DESC: [MessageHandler(filters.TEXT & ~filters.COMMAND, feedback_desc)],
    },
    fallbacks=[],
))

app.add_handler(CallbackQueryHandler(read_feedback, pattern="^read_feedback:"))
app.add_handler(CallbackQueryHandler(summary_event, pattern="^summary:"))
app.add_handler(CallbackQueryHandler(subscribe, pattern="^subscribe$"))
app.add_handler(CallbackQueryHandler(unsubscribe, pattern="^unsubscribe$"))
app.add_handler(CallbackQueryHandler(back_to_main, pattern="^back$"))
app.job_queue.run_repeating(check_new_events, interval=15, first=10)

print("Bot started...")
app.run_polling()