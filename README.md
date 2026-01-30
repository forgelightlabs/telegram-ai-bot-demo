# AI-Powered Telegram Bot Demo

A production-ready Telegram chatbot with Claude AI integration, conversation memory, user state management, and human escalation capabilities.

Built by **Forgelight Labs** as a demonstration of AI automation capabilities for customer support and lead management.

## Features

- **🤖 Claude AI Integration** - Intelligent, context-aware responses using Anthropic's Claude API
- **💾 Conversation Memory** - SQLite-backed persistent memory across sessions
- **📊 User State Management** - Tracks users through funnel stages (new → engaged → qualified → escalated)
- **🙋 Human Escalation** - Automatic detection when human assistance is needed + admin notifications
- **🇮🇹 Multi-language Ready** - Configured for Italian with easy localization
- **📝 Full Logging** - Comprehensive logging for monitoring and debugging

## Architecture

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   Telegram      │────▶│   Bot Server    │────▶│   Claude API    │
│   User          │◀────│   (Python)      │◀────│   (Anthropic)   │
└─────────────────┘     └────────┬────────┘     └─────────────────┘
                                 │
                                 ▼
                        ┌─────────────────┐
                        │   SQLite DB     │
                        │   - Users       │
                        │   - Messages    │
                        │   - Escalations │
                        └─────────────────┘
```

## Quick Start

### Prerequisites

- Python 3.10+
- Telegram Bot Token (from [@BotFather](https://t.me/BotFather))
- Anthropic API Key

### Installation

1. Clone the repository:
```bash
git clone https://github.com/yourusername/telegram-ai-bot-demo.git
cd telegram-ai-bot-demo
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Configure environment variables:
```bash
cp .env.example .env
# Edit .env with your credentials
```

4. Run the bot:
```bash
python bot.py
```

## Configuration

| Variable | Description | Required |
|----------|-------------|----------|
| `TELEGRAM_BOT_TOKEN` | Bot token from @BotFather | Yes |
| `ANTHROPIC_API_KEY` | Your Anthropic API key | Yes |
| `ADMIN_CHAT_ID` | Chat ID for escalation notifications | No |

## Commands

| Command | Description |
|---------|-------------|
| `/start` | Initialize conversation |
| `/help` | Show available commands |
| `/human` | Request human assistance |
| `/status` | View your current status |

## Database Schema

### Users Table
- `user_id` - Telegram user ID (primary key)
- `username` - Telegram username
- `first_name` - User's first name
- `state` - Current funnel state
- `created_at` - First interaction timestamp
- `last_interaction` - Most recent interaction
- `metadata` - JSON field for custom data

### Conversations Table
- `id` - Message ID
- `user_id` - Reference to user
- `role` - 'user' or 'assistant'
- `content` - Message content
- `timestamp` - Message timestamp

### Escalations Table
- `id` - Escalation ID
- `user_id` - Reference to user
- `reason` - Escalation reason
- `status` - 'pending' / 'resolved'
- `created_at` - Request timestamp
- `resolved_at` - Resolution timestamp

## Deployment (Railway)

1. Push to GitHub
2. Connect repository to Railway
3. Add environment variables in Railway dashboard
4. Deploy

The bot will automatically start and begin listening for messages.

## Future Enhancements

- [ ] Admin dashboard (Airtable/custom)
- [ ] RAG system for knowledge base
- [ ] Advanced analytics
- [ ] Automated training pipelines
- [ ] Multi-bot management

## Tech Stack

- **Runtime**: Python 3.10+
- **Telegram**: python-telegram-bot
- **AI**: Anthropic Claude API
- **Database**: SQLite (upgradeable to PostgreSQL)
- **Deployment**: Railway / Docker

## License

MIT License - Built by Forgelight Labs

---

**Contact**: For questions about this demo or AI automation services, reach out to Forgelight Labs.
