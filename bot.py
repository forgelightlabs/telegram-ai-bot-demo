"""
Forgelight Labs - AI-Powered Telegram Bot Demo
Built by David @ Forgelight Labs

Features:
- Claude API integration for intelligent responses
- SQLite-backed conversation memory
- User state management (new → engaged → qualified → escalated)
- Human escalation with admin notification
- Italian language support ready

Author: David (Forgelight Labs)
"""

import os
import sqlite3
import json
import logging
from datetime import datetime
from typing import Optional
from dotenv import load_dotenv

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)
import anthropic

# Load environment variables
load_dotenv()

# Configuration
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID")  # For escalation notifications

# Logging setup
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Initialize Anthropic client
client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

# User states
class UserState:
    NEW = "new"
    ENGAGED = "engaged"
    QUALIFIED = "qualified"
    ESCALATED = "escalated"


# =============================================================================
# DATABASE FUNCTIONS
# =============================================================================

def init_database():
    """Initialize SQLite database for conversation memory and user tracking."""
    conn = sqlite3.connect("bot_memory.db")
    cursor = conn.cursor()
    
    # Users table - tracks state and metadata
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            state TEXT DEFAULT 'new',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_interaction TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            metadata TEXT DEFAULT '{}'
        )
    """)
    
    # Conversations table - stores message history
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            role TEXT,
            content TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (user_id)
        )
    """)
    
    # Escalations table - tracks human handoff requests
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS escalations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            reason TEXT,
            status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            resolved_at TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (user_id)
        )
    """)
    
    conn.commit()
    conn.close()
    logger.info("Database initialized successfully")


def get_or_create_user(user_id: int, username: str = None, first_name: str = None) -> dict:
    """Get existing user or create new one."""
    conn = sqlite3.connect("bot_memory.db")
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    
    if row:
        # Update last interaction
        cursor.execute(
            "UPDATE users SET last_interaction = ? WHERE user_id = ?",
            (datetime.now(), user_id)
        )
        conn.commit()
        user = {
            "user_id": row[0],
            "username": row[1],
            "first_name": row[2],
            "state": row[3],
            "created_at": row[4],
            "last_interaction": row[5],
            "metadata": json.loads(row[6])
        }
    else:
        # Create new user
        cursor.execute(
            """INSERT INTO users (user_id, username, first_name, state) 
               VALUES (?, ?, ?, ?)""",
            (user_id, username, first_name, UserState.NEW)
        )
        conn.commit()
        user = {
            "user_id": user_id,
            "username": username,
            "first_name": first_name,
            "state": UserState.NEW,
            "metadata": {}
        }
        logger.info(f"New user created: {user_id}")
    
    conn.close()
    return user


def update_user_state(user_id: int, new_state: str):
    """Update user's state in the funnel."""
    conn = sqlite3.connect("bot_memory.db")
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE users SET state = ? WHERE user_id = ?",
        (new_state, user_id)
    )
    conn.commit()
    conn.close()
    logger.info(f"User {user_id} state updated to: {new_state}")


def save_message(user_id: int, role: str, content: str):
    """Save a message to conversation history."""
    conn = sqlite3.connect("bot_memory.db")
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO conversations (user_id, role, content) VALUES (?, ?, ?)",
        (user_id, role, content)
    )
    conn.commit()
    conn.close()


def get_conversation_history(user_id: int, limit: int = 10) -> list:
    """Retrieve recent conversation history for context."""
    conn = sqlite3.connect("bot_memory.db")
    cursor = conn.cursor()
    cursor.execute(
        """SELECT role, content FROM conversations 
           WHERE user_id = ? 
           ORDER BY timestamp DESC LIMIT ?""",
        (user_id, limit)
    )
    rows = cursor.fetchall()
    conn.close()
    
    # Reverse to get chronological order
    messages = [{"role": row[0], "content": row[1]} for row in reversed(rows)]
    return messages


def create_escalation(user_id: int, reason: str) -> int:
    """Create an escalation request for human review."""
    conn = sqlite3.connect("bot_memory.db")
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO escalations (user_id, reason) VALUES (?, ?)",
        (user_id, reason)
    )
    escalation_id = cursor.lastrowid
    conn.commit()
    conn.close()
    
    # Update user state
    update_user_state(user_id, UserState.ESCALATED)
    
    return escalation_id


# =============================================================================
# AI RESPONSE GENERATION
# =============================================================================

# System prompt - customizable for client's business
SYSTEM_PROMPT = """You are a friendly and professional customer support assistant for an Italian online community. 

Your role:
- Answer questions helpfully and accurately in Italian (or the user's language)
- Guide users through the community's services and offerings
- Qualify leads by understanding their needs
- Know when to escalate to a human operator

Guidelines:
- Be warm, professional, and concise
- If you don't know something specific about the business, say so honestly
- If a user seems frustrated, confused, or asks to speak to a human, acknowledge this
- Never make up information about products, prices, or policies

When you detect the user wants human assistance, include [ESCALATE] in your response.

Remember: You're representing a real business. Accuracy matters more than speed."""


def generate_ai_response(user_id: int, user_message: str, user_state: str) -> str:
    """Generate AI response using Claude with conversation context."""
    
    # Get conversation history for context
    history = get_conversation_history(user_id, limit=10)
    
    # Build messages for Claude
    messages = []
    for msg in history:
        messages.append({
            "role": msg["role"],
            "content": msg["content"]
        })
    
    # Add current user message
    messages.append({
        "role": "user",
        "content": user_message
    })
    
    # Add state context to system prompt
    state_context = f"\n\nCurrent user state: {user_state}"
    if user_state == UserState.NEW:
        state_context += "\nThis is a new user. Be welcoming and helpful."
    elif user_state == UserState.ENGAGED:
        state_context += "\nThis user has been engaging. Continue building rapport."
    elif user_state == UserState.QUALIFIED:
        state_context += "\nThis is a qualified lead. Focus on their specific needs."
    
    try:
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1024,
            system=SYSTEM_PROMPT + state_context,
            messages=messages
        )
        
        ai_response = response.content[0].text
        return ai_response
        
    except Exception as e:
        logger.error(f"Error generating AI response: {e}")
        return "Mi scuso, si è verificato un errore tecnico. Riprova tra poco. (I apologize, a technical error occurred. Please try again shortly.)"


# =============================================================================
# TELEGRAM HANDLERS
# =============================================================================

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command."""
    user = update.effective_user
    db_user = get_or_create_user(user.id, user.username, user.first_name)
    
    welcome_message = f"""Ciao {user.first_name}! 👋

Benvenuto! Sono l'assistente virtuale della community. 

Come posso aiutarti oggi?

---
Hello {user.first_name}! 👋

Welcome! I'm the community's virtual assistant.

How can I help you today?"""
    
    await update.message.reply_text(welcome_message)
    
    # Save the interaction
    save_message(user.id, "assistant", welcome_message)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /help command."""
    help_text = """📋 Comandi disponibili / Available commands:

/start - Inizia una conversazione / Start a conversation
/help - Mostra questo messaggio / Show this message
/human - Richiedi assistenza umana / Request human assistance
/status - Vedi il tuo stato / See your status

Puoi anche semplicemente scrivermi un messaggio!
You can also just send me a message!"""
    
    await update.message.reply_text(help_text)


async def human_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /human command - explicit escalation request."""
    user = update.effective_user
    
    # Create escalation
    escalation_id = create_escalation(user.id, "User requested human assistance via /human command")
    
    response = """🙋 Richiesta ricevuta!

Ho notificato il team. Un operatore ti contatterà il prima possibile.

Nel frattempo, posso comunque aiutarti con domande generali.

---
🙋 Request received!

I've notified the team. An operator will contact you as soon as possible.

In the meantime, I can still help with general questions."""
    
    await update.message.reply_text(response)
    
    # Notify admin if configured
    if ADMIN_CHAT_ID:
        admin_message = f"""🚨 ESCALATION REQUEST

User: {user.first_name} (@{user.username})
User ID: {user.id}
Escalation ID: #{escalation_id}
Reason: User requested human assistance

Please respond to this user."""
        
        try:
            await context.bot.send_message(
                chat_id=ADMIN_CHAT_ID,
                text=admin_message
            )
        except Exception as e:
            logger.error(f"Failed to notify admin: {e}")


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /status command - show user their status."""
    user = update.effective_user
    db_user = get_or_create_user(user.id)
    
    state_descriptions = {
        UserState.NEW: "🆕 Nuovo utente / New user",
        UserState.ENGAGED: "💬 In conversazione / Engaged",
        UserState.QUALIFIED: "⭐ Lead qualificato / Qualified lead",
        UserState.ESCALATED: "🙋 In attesa di operatore / Waiting for operator"
    }
    
    status_text = f"""📊 Il tuo stato / Your status:

{state_descriptions.get(db_user['state'], 'Unknown')}

User ID: {user.id}
Membro dal / Member since: {db_user.get('created_at', 'N/A')}"""
    
    await update.message.reply_text(status_text)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle incoming text messages."""
    user = update.effective_user
    user_message = update.message.text
    
    # Get or create user
    db_user = get_or_create_user(user.id, user.username, user.first_name)
    
    # Save user message
    save_message(user.id, "user", user_message)
    
    # Update state if new user sends a message (they're now engaged)
    if db_user["state"] == UserState.NEW:
        update_user_state(user.id, UserState.ENGAGED)
        db_user["state"] = UserState.ENGAGED
    
    # Generate AI response
    logger.info(f"Generating response for user {user.id}: {user_message[:50]}...")
    ai_response = generate_ai_response(user.id, user_message, db_user["state"])
    
    # Check for escalation trigger
    if "[ESCALATE]" in ai_response:
        # Remove the marker and create escalation
        ai_response = ai_response.replace("[ESCALATE]", "").strip()
        escalation_id = create_escalation(user.id, f"AI detected need for escalation. Last message: {user_message}")
        
        # Add escalation notice
        ai_response += "\n\n---\n🙋 Ho notificato il team per assisterti meglio. / I've notified the team to assist you better."
        
        # Notify admin
        if ADMIN_CHAT_ID:
            admin_message = f"""🚨 AI-TRIGGERED ESCALATION

User: {user.first_name} (@{user.username})
User ID: {user.id}
Escalation ID: #{escalation_id}
Last message: {user_message}

Please review this conversation."""
            
            try:
                await context.bot.send_message(
                    chat_id=ADMIN_CHAT_ID,
                    text=admin_message
                )
            except Exception as e:
                logger.error(f"Failed to notify admin: {e}")
    
    # Save AI response
    save_message(user.id, "assistant", ai_response)
    
    # Send response
    await update.message.reply_text(ai_response)


async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle errors."""
    logger.error(f"Update {update} caused error {context.error}")


# =============================================================================
# MAIN
# =============================================================================

def main():
    """Start the bot."""
    # Validate configuration
    if not TELEGRAM_BOT_TOKEN:
        raise ValueError("TELEGRAM_BOT_TOKEN not set in environment")
    if not ANTHROPIC_API_KEY:
        raise ValueError("ANTHROPIC_API_KEY not set in environment")
    
    # Initialize database
    init_database()
    
    # Create application
    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    
    # Add handlers
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("human", human_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    # Add error handler
    application.add_error_handler(error_handler)
    
    # Start bot
    logger.info("🚀 Bot starting...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
