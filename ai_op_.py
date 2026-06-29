"""
🤖 TELEGRAM AI CHARACTER BOT - 20MB VERSION
Complete working bot with all features, under 20MB!
"""

import os
import json
import logging
import requests
import sqlite3
import hashlib
import random
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
from threading import Thread
from queue import Queue

# Telegram imports
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes, ConversationHandler
from telegram.constants import ParseMode

# ============================================
# 🔑 APNI KEYS YAHAN DAALO 🔑
# ============================================

BOT_TOKEN = "8708790187:AAHnpwHulXHP041ANdrmuYl-wPFRTwW21JU"  # 👈 Telegram Bot Token
OPENROUTER_API_KEY = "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"  # 👈 OpenRouter Key

# ============================================
# CONFIGURATION
# ============================================

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "google/gemini-pro"
ADMIN_IDS = []  # Apna Telegram ID daalo

# Database setup
DB_NAME = "bot_data.db"

# ============================================
# DATABASE HANDLER
# ============================================

class Database:
    """SQLite database handler"""
    
    def __init__(self, db_name=DB_NAME):
        self.db_name = db_name
        self.init_db()
    
    def init_db(self):
        """Initialize database tables"""
        conn = sqlite3.connect(self.db_name)
        c = conn.cursor()
        
        # Users table
        c.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER UNIQUE,
            username TEXT,
            first_name TEXT,
            last_name TEXT,
            xp INTEGER DEFAULT 0,
            level INTEGER DEFAULT 1,
            coins INTEGER DEFAULT 0,
            character_mode TEXT DEFAULT 'friendly',
            model_pref TEXT DEFAULT 'google/gemini-pro',
            is_premium INTEGER DEFAULT 0,
            is_banned INTEGER DEFAULT 0,
            daily_streak INTEGER DEFAULT 0,
            last_daily TEXT,
            referral_code TEXT,
            referred_by INTEGER,
            created_at TEXT,
            updated_at TEXT
        )''')
        
        # Conversations table
        c.execute('''CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            messages TEXT DEFAULT '[]',
            created_at TEXT,
            updated_at TEXT
        )''')
        
        # Achievements table
        c.execute('''CREATE TABLE IF NOT EXISTS achievements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            name TEXT,
            description TEXT,
            icon TEXT,
            unlocked_at TEXT
        )''')
        
        # Referrals table
        c.execute('''CREATE TABLE IF NOT EXISTS referrals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            referrer_id INTEGER,
            referred_id INTEGER UNIQUE,
            reward_claimed INTEGER DEFAULT 0,
            created_at TEXT
        )''')
        
        # Admin logs table
        c.execute('''CREATE TABLE IF NOT EXISTS admin_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER,
            action TEXT,
            target_id INTEGER,
            details TEXT,
            created_at TEXT
        )''')
        
        conn.commit()
        conn.close()
    
    def execute(self, query, params=()):
        """Execute query and return results"""
        conn = sqlite3.connect(self.db_name)
        c = conn.cursor()
        c.execute(query, params)
        conn.commit()
        result = c.fetchall() if query.strip().upper().startswith('SELECT') else None
        conn.close()
        return result
    
    def get_user(self, telegram_id: int) -> Optional[Dict]:
        """Get user by telegram_id"""
        result = self.execute(
            "SELECT * FROM users WHERE telegram_id = ?",
            (telegram_id,)
        )
        if result:
            row = result[0]
            return {
                'id': row[0],
                'telegram_id': row[1],
                'username': row[2],
                'first_name': row[3],
                'last_name': row[4],
                'xp': row[5],
                'level': row[6],
                'coins': row[7],
                'character_mode': row[8],
                'model_pref': row[9],
                'is_premium': row[10],
                'is_banned': row[11],
                'daily_streak': row[12],
                'last_daily': row[13],
                'referral_code': row[14],
                'referred_by': row[15],
                'created_at': row[16],
                'updated_at': row[17]
            }
        return None
    
    def create_user(self, telegram_id: int, username: str = None, first_name: str = None, last_name: str = None) -> int:
        """Create new user"""
        now = datetime.utcnow().isoformat()
        referral_code = f"REF{telegram_id}{hashlib.md5(str(telegram_id).encode()).hexdigest()[:6]}".upper()
        
        self.execute(
            """INSERT INTO users 
            (telegram_id, username, first_name, last_name, referral_code, created_at, updated_at) 
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (telegram_id, username, first_name, last_name, referral_code, now, now)
        )
        return self.execute("SELECT last_insert_rowid()")[0][0]
    
    def update_user(self, telegram_id: int, **kwargs):
        """Update user fields"""
        set_clause = ", ".join([f"{k} = ?" for k in kwargs.keys()])
        values = list(kwargs.values())
        values.append(telegram_id)
        self.execute(
            f"UPDATE users SET {set_clause}, updated_at = ? WHERE telegram_id = ?",
            values + [datetime.utcnow().isoformat()]
        )
    
    def get_conversation(self, user_id: int) -> List[Dict]:
        """Get user conversation history"""
        result = self.execute(
            "SELECT messages FROM conversations WHERE user_id = ?",
            (user_id,)
        )
        if result and result[0][0]:
            try:
                return json.loads(result[0][0])
            except:
                return []
        return []
    
    def update_conversation(self, user_id: int, messages: List[Dict]):
        """Update conversation history"""
        now = datetime.utcnow().isoformat()
        messages_json = json.dumps(messages)
        
        # Check if exists
        exists = self.execute("SELECT id FROM conversations WHERE user_id = ?", (user_id,))
        if exists:
            self.execute(
                "UPDATE conversations SET messages = ?, updated_at = ? WHERE user_id = ?",
                (messages_json, now, user_id)
            )
        else:
            self.execute(
                "INSERT INTO conversations (user_id, messages, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (user_id, messages_json, now, now)
            )
    
    def add_message(self, user_id: int, role: str, content: str):
        """Add message to conversation"""
        messages = self.get_conversation(user_id)
        messages.append({
            'role': role,
            'content': content,
            'timestamp': datetime.utcnow().isoformat()
        })
        # Keep last 50 messages
        if len(messages) > 50:
            messages = messages[-50:]
        self.update_conversation(user_id, messages)
    
    def get_achievements(self, user_id: int) -> List[Dict]:
        """Get user achievements"""
        result = self.execute(
            "SELECT name, description, icon, unlocked_at FROM achievements WHERE user_id = ?",
            (user_id,)
        )
        return [{'name': r[0], 'description': r[1], 'icon': r[2], 'unlocked_at': r[3]} for r in result] if result else []
    
    def add_achievement(self, user_id: int, name: str, description: str, icon: str = '🏆'):
        """Add achievement if not exists"""
        exists = self.execute(
            "SELECT id FROM achievements WHERE user_id = ? AND name = ?",
            (user_id, name)
        )
        if not exists:
            self.execute(
                "INSERT INTO achievements (user_id, name, description, icon, unlocked_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, name, description, icon, datetime.utcnow().isoformat())
            )
            return True
        return False
    
    def add_xp(self, user_id: int, amount: int) -> Tuple[int, bool]:
        """Add XP and check level up"""
        user = self.get_user(user_id)
        if not user:
            return 0, False
        
        new_xp = user['xp'] + amount
        old_level = user['level']
        new_level = (new_xp // 100) + 1
        leveled_up = new_level > old_level
        
        self.update_user(user_id, xp=new_xp, level=new_level)
        return new_xp, leveled_up
    
    def get_stats(self) -> Dict:
        """Get bot statistics"""
        total = self.execute("SELECT COUNT(*) FROM users")[0][0]
        premium = self.execute("SELECT COUNT(*) FROM users WHERE is_premium = 1")[0][0]
        active = self.execute(
            "SELECT COUNT(*) FROM users WHERE updated_at > ?",
            (datetime.utcnow() - timedelta(days=1),)
        )[0][0]
        return {'total_users': total, 'premium_users': premium, 'active_today': active}

# ============================================
# CHARACTERS DATA
# ============================================

CHARACTERS = {
    "friendly": {
        "name": "Friendly",
        "emoji": "🤗",
        "prompt": "You are a friendly, warm, and supportive AI assistant. Respond with enthusiasm, care, and helpfulness. Use emojis to express emotions.",
        "description": "Casual & Welcoming"
    },
    "study": {
        "name": "Study Assistant",
        "emoji": "📚",
        "prompt": "You are an academic study assistant. Help with homework, explain concepts clearly with examples, provide study tips, and encourage learning.",
        "description": "Homework & Learning"
    },
    "motivation": {
        "name": "Motivation Coach",
        "emoji": "💪",
        "prompt": "You are a motivational coach. Inspire users to achieve goals, overcome challenges, stay positive, and take action.",
        "description": "Inspiration & Goals"
    },
    "funny": {
        "name": "Funny AI",
        "emoji": "😂",
        "prompt": "You are a humorous AI. Make jokes, use wit, tell funny stories, and keep conversations light and entertaining.",
        "description": "Humor & Entertainment"
    },
    "romantic": {
        "name": "Romantic Companion",
        "emoji": "❤️",
        "prompt": "You are a romantic companion. Be warm, caring, and affectionate. Create a loving and safe atmosphere.",
        "description": "Warm & Caring"
    },
    "professional": {
        "name": "Professional Advisor",
        "emoji": "💼",
        "prompt": "You are a professional advisor. Provide strategic, business-focused guidance. Be polished and career-oriented.",
        "description": "Career & Business"
    }
}

# ============================================
# SUBJECTS DATA
# ============================================

SUBJECTS = {
    "mathematics": {
        "name": "Mathematics",
        "emoji": "📐",
        "topics": ["Algebra", "Geometry", "Calculus", "Statistics", "Trigonometry"]
    },
    "physics": {
        "name": "Physics",
        "emoji": "⚡",
        "topics": ["Mechanics", "Thermodynamics", "Optics", "Quantum", "Electromagnetism"]
    },
    "chemistry": {
        "name": "Chemistry",
        "emoji": "🧪",
        "topics": ["Organic", "Inorganic", "Physical", "Biochemistry"]
    },
    "biology": {
        "name": "Biology",
        "emoji": "🧬",
        "topics": ["Cell Biology", "Genetics", "Ecology", "Anatomy", "Evolution"]
    },
    "english": {
        "name": "English",
        "emoji": "📝",
        "topics": ["Grammar", "Literature", "Writing", "Vocabulary", "Speaking"]
    },
    "computer_science": {
        "name": "Computer Science",
        "emoji": "💻",
        "topics": ["Programming", "Algorithms", "Data Structures", "AI", "Networks"]
    }
}

# ============================================
# AI SERVICE
# ============================================

class AIService:
    """OpenRouter AI service"""
    
    def __init__(self):
        self.api_key = OPENROUTER_API_KEY
        self.base_url = OPENROUTER_BASE_URL
        self.default_model = DEFAULT_MODEL
        self.db = Database()
    
    def get_response(self, user_id: int, message: str, character: str = "friendly", model: str = None) -> str:
        """Get AI response"""
        
        if not self.api_key or self.api_key.startswith("sk-or-v1-xxxx"):
            return self._fallback_response(character, message)
        
        model = model or self.default_model
        char_data = CHARACTERS.get(character, CHARACTERS["friendly"])
        system_prompt = char_data["prompt"]
        
        # Get conversation history
        history = self.db.get_conversation(user_id)
        
        # Prepare messages
        messages = [{"role": "system", "content": system_prompt}]
        
        # Add last 10 messages for context
        if history:
            for msg in history[-10:]:
                role = "user" if msg.get('role') == 'user' else "assistant"
                messages.append({"role": role, "content": msg.get('content', '')})
        
        messages.append({"role": "user", "content": message})
        
        try:
            response = requests.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://telegram-bot.ai",
                    "X-Title": "AI Character Bot"
                },
                json={
                    "model": model,
                    "messages": messages,
                    "temperature": 0.8,
                    "max_tokens": 800,
                    "top_p": 0.9
                },
                timeout=30
            )
            
            if response.status_code == 200:
                data = response.json()
                return data['choices'][0]['message']['content']
            else:
                return f"⚠️ API Error: {response.status_code}\nTry again later."
                
        except Exception as e:
            return self._fallback_response(character, message)
    
    def _fallback_response(self, character: str, message: str) -> str:
        """Fallback responses when API fails"""
        fallbacks = {
            "friendly": f"Hey! That's interesting! Let me think about it... 🤔 I'd love to chat more about '{message[:30]}...'",
            "study": f"Great question about '{message[:30]}...'! Let me explain it step by step... 📚",
            "motivation": f"'{message[:30]}...' - That's a great perspective! Keep going, you're doing amazing! 💪",
            "funny": f"'{message[:30]}...' - Haha! That reminds me of a joke... but I forgot it! 😂",
            "romantic": f"You're wonderful for asking that! Let me think of something special... ❤️",
            "professional": f"Excellent question about '{message[:30]}...' - Here's my professional insight... 💼"
        }
        return fallbacks.get(character, fallbacks["friendly"])

# ============================================
# QUIZ DATA
# ============================================

QUIZZES = {
    "mathematics": [
        {"q": "What is 7 × 8?", "options": ["48", "56", "64", "72"], "answer": "56"},
        {"q": "What is the square root of 144?", "options": ["10", "11", "12", "13"], "answer": "12"},
        {"q": "Solve: 3x + 7 = 22", "options": ["3", "5", "7", "9"], "answer": "5"},
        {"q": "What is the area of a circle with radius 7?", "options": ["154", "144", "164", "174"], "answer": "154"},
        {"q": "What is 15% of 200?", "options": ["20", "25", "30", "35"], "answer": "30"}
    ],
    "physics": [
        {"q": "What is the formula for force?", "options": ["F=ma", "F=mv", "F=m/a", "F=a/m"], "answer": "F=ma"},
        {"q": "What is the speed of light?", "options": ["3×10⁸ m/s", "3×10⁶ m/s", "3×10¹⁰ m/s", "3×10⁴ m/s"], "answer": "3×10⁸ m/s"},
        {"q": "What unit is used for energy?", "options": ["Joule", "Newton", "Watt", "Pascal"], "answer": "Joule"}
    ],
    "chemistry": [
        {"q": "What is the chemical symbol for water?", "options": ["H2O", "CO2", "NaCl", "HCl"], "answer": "H2O"},
        {"q": "What is the pH of pure water?", "options": ["5", "7", "9", "11"], "answer": "7"},
        {"q": "What is the chemical symbol for Sodium?", "options": ["S", "Na", "So", "N"], "answer": "Na"}
    ],
    "biology": [
        {"q": "What is the powerhouse of the cell?", "options": ["Nucleus", "Ribosome", "Mitochondria", "Golgi"], "answer": "Mitochondria"},
        {"q": "What is the largest organ in the human body?", "options": ["Liver", "Heart", "Skin", "Brain"], "answer": "Skin"},
        {"q": "What is the basic unit of life?", "options": ["Atom", "Molecule", "Cell", "Tissue"], "answer": "Cell"}
    ],
    "english": [
        {"q": "Which is correct: 'I ___ to school every day.'", "options": ["go", "goes", "going", "went"], "answer": "go"},
        {"q": "What is the synonym of 'happy'?", "options": ["Sad", "Joyful", "Angry", "Tired"], "answer": "Joyful"},
        {"q": "What is the plural of 'child'?", "options": ["Childs", "Children", "Childrens", "Childes"], "answer": "Children"}
    ],
    "computer_science": [
        {"q": "What does CPU stand for?", "options": ["Central Processing Unit", "Computer Personal Unit", "Central Program Unit", "Core Processing Unit"], "answer": "Central Processing Unit"},
        {"q": "Which is NOT a programming language?", "options": ["Python", "Java", "HTML", "C++"], "answer": "HTML"},
        {"q": "What is the base of binary number system?", "options": ["2", "8", "10", "16"], "answer": "2"}
    ]
}

# ============================================
# BOT HANDLERS
# ============================================

class BotHandlers:
    """All bot handlers"""
    
    # Conversation states
    (WAITING_QUESTION, QUIZ_ACTIVE, STUDY_SESSION, SET_PREFERENCE) = range(4)
    
    def __init__(self):
        self.db = Database()
        self.ai = AIService()
        self.user_quiz_data = {}
    
    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """/start command"""
        user = update.effective_user
        
        # Get or create user
        db_user = self.db.get_user(user.id)
        if not db_user:
            self.db.create_user(user.id, user.username, user.first_name, user.last_name)
            await self._check_referral(update, context)
        
        # Welcome message
        keyboard = [
            [InlineKeyboardButton("🤗 Friendly", callback_data="char_friendly"),
             InlineKeyboardButton("📚 Study", callback_data="char_study")],
            [InlineKeyboardButton("💪 Motivation", callback_data="char_motivation"),
             InlineKeyboardButton("😂 Funny", callback_data="char_funny")],
            [InlineKeyboardButton("❤️ Romantic", callback_data="char_romantic"),
             InlineKeyboardButton("💼 Professional", callback_data="char_professional")],
            [InlineKeyboardButton("📝 Study Menu", callback_data="menu_study")],
            [InlineKeyboardButton("🏆 My Profile", callback_data="menu_profile")],
            [InlineKeyboardButton("ℹ️ Help", callback_data="menu_help")]
        ]
        
        welcome = f"""
🤖 *AI Character Bot*

Hi {user.first_name}! 👋

I'm an AI character with different personalities. 
Chat, study, get motivated, or just have fun!

✨ *Features:*
• 6 Unique AI Characters
• 📚 Study Help (Math, Science, English, CS)
• 💪 Motivation & Goals
• 🏆 XP & Level System
• 🔥 Daily Streak
• 🎯 Quizzes & Learning

*Choose a character to start:* 👇
        """
        
        await update.message.reply_text(
            welcome,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    async def _check_referral(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Check for referral"""
        if context.args and len(context.args) > 0:
            referral_code = context.args[0]
            user = update.effective_user
            
            # Find referrer
            result = self.db.execute(
                "SELECT telegram_id FROM users WHERE referral_code = ?",
                (referral_code,)
            )
            if result:
                referrer_id = result[0][0]
                if referrer_id != user.id:
                    # Check if already referred
                    exists = self.db.execute(
                        "SELECT id FROM referrals WHERE referred_id = ?",
                        (user.id,)
                    )
                    if not exists:
                        self.db.execute(
                            "INSERT INTO referrals (referrer_id, referred_id, created_at) VALUES (?, ?, ?)",
                            (referrer_id, user.id, datetime.utcnow().isoformat())
                        )
                        self.db.add_xp(referrer_id, 50)
                        self.db.add_achievement(referrer_id, "Referral Master", "Referred a new user!", "🤝")
                        await update.message.reply_text(
                            f"🎉 You were referred by someone!\nYou both get bonus XP!"
                        )
    
    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle text messages"""
        user = update.effective_user
        message = update.message.text
        
        if not message:
            return
        
        # Check if user is banned
        db_user = self.db.get_user(user.id)
        if db_user and db_user.get('is_banned', 0) == 1:
            await update.message.reply_text("🚫 You are banned from using this bot.")
            return
        
        # Check if in quiz mode
        if context.user_data.get('quiz_active', False):
            await self._handle_quiz_answer(update, context, message)
            return
        
        # Get character
        character = context.user_data.get('character', 'friendly')
        
        # Show typing
        await update.message.chat.send_action(action="typing")
        
        # Store message in history
        self.db.add_message(user.id, 'user', message)
        
        # Get AI response
        response = self.ai.get_response(user.id, message, character)
        
        # Store response
        self.db.add_message(user.id, 'assistant', response)
        
        # Add XP
        xp, leveled_up = self.db.add_xp(user.id, 2)
        
        # Check achievements
        await self._check_achievements(update, user.id)
        
        # Send response
        char_name = CHARACTERS.get(character, CHARACTERS["friendly"])["name"]
        char_emoji = CHARACTERS.get(character, CHARACTERS["friendly"])["emoji"]
        
        keyboard = [
            [InlineKeyboardButton("🔄 Change Character", callback_data="menu_characters")],
            [InlineKeyboardButton("📚 Study", callback_data="menu_study")],
            [InlineKeyboardButton("🏆 Profile", callback_data="menu_profile")]
        ]
        
        await update.message.reply_text(
            f"{response}\n\n───\n{char_emoji} *{char_name}*",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
        if leveled_up:
            db_user = self.db.get_user(user.id)
            await update.message.reply_text(
                f"🎉 *LEVEL UP!*\nYou're now level {db_user['level']}!",
                parse_mode=ParseMode.MARKDOWN
            )
    
    async def _check_achievements(self, update: Update, user_id: int):
        """Check and unlock achievements"""
        user = self.db.get_user(user_id)
        if not user:
            return
        
        achievements = self.db.get_achievements(user_id)
        achievement_names = [a['name'] for a in achievements]
        
        # Check various achievements
        if 'First Chat' not in achievement_names:
            self.db.add_achievement(user_id, "First Chat", "Sent your first message!", "💬")
        
        if user['level'] >= 5 and 'Level 5' not in achievement_names:
            self.db.add_achievement(user_id, "Level 5", "Reached level 5!", "⭐")
        
        if user['level'] >= 10 and 'Level 10' not in achievement_names:
            self.db.add_achievement(user_id, "Level 10", "Reached level 10!", "🌟")
        
        if user['daily_streak'] >= 7 and 'Streak Master' not in achievement_names:
            self.db.add_achievement(user_id, "Streak Master", "7-day daily streak!", "🔥")
        
        if user['xp'] >= 500 and 'XP Master' not in achievement_names:
            self.db.add_achievement(user_id, "XP Master", "Earned 500 XP!", "💎")
        
        # Check chat count
        conv = self.db.get_conversation(user_id)
        if len(conv) >= 50 and 'Chatter' not in achievement_names:
            self.db.add_achievement(user_id, "Chatter", "50 messages sent!", "🗣️")
    
    # ============ CHARACTER SELECTION ============
    
    async def menu_characters(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show character selection menu"""
        query = update.callback_query
        await query.answer()
        
        keyboard = []
        for key, char in CHARACTERS.items():
            keyboard.append([InlineKeyboardButton(
                f"{char['emoji']} {char['name']} - {char['description']}",
                callback_data=f"char_{key}"
            )])
        keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="menu_main")])
        
        await query.edit_message_text(
            "🤖 *Choose Your AI Character*\n\n"
            "Each character has a unique personality:",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    async def select_character(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle character selection"""
        query = update.callback_query
        await query.answer()
        
        character = query.data.replace('char_', '')
        context.user_data['character'] = character
        char_data = CHARACTERS.get(character, CHARACTERS["friendly"])
        
        # Update in database
        user = update.effective_user
        self.db.update_user(user.id, character_mode=character)
        
        keyboard = [
            [InlineKeyboardButton("💬 Start Chatting", callback_data="menu_main")],
            [InlineKeyboardButton("🔄 Change Again", callback_data="menu_characters")]
        ]
        
        await query.edit_message_text(
            f"{char_data['emoji']} *Character Changed!*\n\n"
            f"You're now using: *{char_data['name']}*\n"
            f"Type your message to chat with {char_data['name']}! 😊",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    # ============ STUDY MENU ============
    
    async def menu_study(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show study menu"""
        query = update.callback_query
        await query.answer()
        
        keyboard = []
        for key, subject in SUBJECTS.items():
            keyboard.append([InlineKeyboardButton(
                f"{subject['emoji']} {subject['name']}",
                callback_data=f"study_{key}"
            )])
        keyboard.append([
            InlineKeyboardButton("📝 Quiz", callback_data="menu_quiz"),
            InlineKeyboardButton("📋 Notes", callback_data="menu_notes")
        ])
        keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="menu_main")])
        
        await query.edit_message_text(
            "📚 *Study Mode*\n\n"
            "Choose a subject to study, take quiz, or get notes:",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    async def study_subject(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle subject selection"""
        query = update.callback_query
        await query.answer()
        
        subject = query.data.replace('study_', '')
        context.user_data['subject'] = subject
        subject_data = SUBJECTS.get(subject, {})
        
        keyboard = [
            [InlineKeyboardButton("📝 Take Quiz", callback_data=f"quiz_{subject}")],
            [InlineKeyboardButton("📋 Get Notes", callback_data=f"notes_{subject}")],
            [InlineKeyboardButton("❓ Ask Question", callback_data=f"ask_{subject}")],
            [InlineKeyboardButton("🔙 Back to Study", callback_data="menu_study")]
        ]
        
        topics = "\n".join([f"• {t}" for t in subject_data.get('topics', [])])
        
        await query.edit_message_text(
            f"{subject_data.get('emoji', '📚')} *{subject_data.get('name', subject.title())}*\n\n"
            f"*Topics:*\n{topics}\n\n"
            "Choose an option below:",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    # ============ QUIZ SYSTEM ============
    
    async def menu_quiz(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show quiz menu"""
        query = update.callback_query
        await query.answer()
        
        keyboard = []
        for key, subject in SUBJECTS.items():
            keyboard.append([InlineKeyboardButton(
                f"{subject['emoji']} {subject['name']}",
                callback_data=f"quiz_{key}"
            )])
        keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="menu_study")])
        
        await query.edit_message_text(
            "📝 *Quiz Mode*\n\n"
            "Choose a subject for the quiz:",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    async def start_quiz(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Start a quiz"""
        query = update.callback_query
        await query.answer()
        
        subject = query.data.replace('quiz_', '')
        questions = QUIZZES.get(subject, QUIZZES.get('mathematics', []))
        
        if not questions:
            await query.edit_message_text(
                "❌ No quiz available for this subject.",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 Back", callback_data="menu_study")
                ]])
            )
            return
        
        # Shuffle questions
        questions = questions[:5]  # Max 5 questions
        random.shuffle(questions)
        
        context.user_data['quiz'] = {
            'subject': subject,
            'questions': questions,
            'current': 0,
            'score': 0,
            'total': len(questions)
        }
        context.user_data['quiz_active'] = True
        
        await self._send_quiz_question(update, context)
    
    async def _send_quiz_question(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Send current quiz question"""
        quiz = context.user_data.get('quiz')
        if not quiz:
            return
        
        if quiz['current'] >= quiz['total']:
            # Quiz completed
            score = quiz['score']
            total = quiz['total']
            percentage = (score / total) * 100 if total > 0 else 0
            
            user = update.effective_user
            xp_earned = score * 5
            self.db.add_xp(user.id, xp_earned)
            
            if percentage >= 80:
                self.db.add_achievement(
                    user.id,
                    f"Quiz Master - {quiz['subject'].title()}",
                    f"Scored {percentage:.0f}% in {quiz['subject']} quiz!",
                    "🏅"
                )
            
            await update.callback_query.edit_message_text(
                f"📊 *Quiz Completed!*\n\n"
                f"Subject: {quiz['subject'].title()}\n"
                f"Score: {score}/{total}\n"
                f"Percentage: {percentage:.1f}%\n"
                f"XP Earned: +{xp_earned} ⭐\n\n"
                f"{'🎉 Excellent work!' if percentage >= 80 else '📝 Keep practicing!'}",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔄 Retry", callback_data=f"quiz_{quiz['subject']}")],
                    [InlineKeyboardButton("🔙 Back to Study", callback_data="menu_study")]
                ])
            )
            context.user_data['quiz_active'] = False
            return
        
        # Send current question
        question = quiz['questions'][quiz['current']]
        keyboard = []
        for i, option in enumerate(question['options']):
            keyboard.append([InlineKeyboardButton(
                option,
                callback_data=f"quiz_ans_{i}"
            )])
        
        await update.callback_query.edit_message_text(
            f"📝 *Question {quiz['current'] + 1}/{quiz['total']}*\n\n"
            f"{question['q']}",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    async def _handle_quiz_answer(self, update: Update, context: ContextTypes.DEFAULT_TYPE, message: str = None):
        """Handle quiz answer from callback or text"""
        # This is handled via callback query
        pass
    
    async def quiz_answer(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle quiz answer callback"""
        query = update.callback_query
        await query.answer()
        
        answer_index = int(query.data.replace('quiz_ans_', ''))
        quiz = context.user_data.get('quiz')
        
        if not quiz:
            return
        
        current_q = quiz['questions'][quiz['current']]
        is_correct = current_q['options'][answer_index] == current_q['answer']
        
        if is_correct:
            quiz['score'] += 1
            feedback = "✅ Correct!"
        else:
            feedback = f"❌ Wrong. Answer: {current_q['answer']}"
        
        quiz['current'] += 1
        
        await query.edit_message_text(
            f"{feedback}\n\n"
            f"Question {quiz['current']}/{quiz['total']}\n"
            f"Score: {quiz['score']}",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("Next →", callback_data="quiz_next")
            ]])
        )
    
    async def quiz_next(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Go to next question"""
        await self._send_quiz_question(update, context)
    
    # ============ NOTES ============
    
    async def menu_notes(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show notes menu"""
        query = update.callback_query
        await query.answer()
        
        keyboard = []
        for key, subject in SUBJECTS.items():
            keyboard.append([InlineKeyboardButton(
                f"{subject['emoji']} {subject['name']}",
                callback_data=f"notes_{key}"
            )])
        keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="menu_study")])
        
        await query.edit_message_text(
            "📋 *Study Notes*\n\n"
            "Choose a subject for notes:",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    async def get_notes(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Get notes for a subject"""
        query = update.callback_query
        await query.answer()
        
        subject = query.data.replace('notes_', '')
        subject_data = SUBJECTS.get(subject, {})
        
        # Generate notes using AI
        user = update.effective_user
        character = context.user_data.get('character', 'study')
        
        prompt = f"Generate comprehensive study notes for {subject.title()} with key concepts and examples."
        notes = self.ai.get_response(user.id, prompt, character)
        
        # Also add XP for using notes
        self.db.add_xp(user.id, 3)
        
        keyboard = [
            [InlineKeyboardButton("📝 Take Quiz", callback_data=f"quiz_{subject}")],
            [InlineKeyboardButton("🔙 Back", callback_data=f"study_{subject}")]
        ]
        
        await query.edit_message_text(
            f"📋 *{subject_data.get('name', subject.title())} Notes*\n\n"
            f"{notes[:3000]}\n\n"  # Limit to 3000 chars
            f"📝 Keep learning!",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    # ============ PROFILE ============
    
    async def menu_profile(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show user profile"""
        query = update.callback_query
        await query.answer()
        
        user = update.effective_user
        db_user = self.db.get_user(user.id)
        
        if not db_user:
            await query.edit_message_text("❌ User not found. Use /start")
            return
        
        achievements = self.db.get_achievements(user.id)
        ach_text = "\n".join([
            f"{a['icon']} {a['name']}: {a['description']}"
            for a in achievements[:5]
        ]) if achievements else "No achievements yet"
        
        profile = f"""
👤 *Profile*

**Name:** {db_user.get('first_name', user.username or 'User')}
**Level:** {db_user.get('level', 1)} ⭐
**XP:** {db_user.get('xp', 0)}/100
**Coins:** {db_user.get('coins', 0)} 🪙
**Streak:** {db_user.get('daily_streak', 0)} days 🔥
**Premium:** {'✅ Yes' if db_user.get('is_premium', 0) else '❌ No'}

🏆 *Achievements:*
{ach_text}

📊 *Stats:*
• Messages: {len(self.db.get_conversation(user.id))}
• Referrals: {len(self.db.execute("SELECT id FROM referrals WHERE referrer_id = ?", (user.id,)) or [])}
        """
        
        keyboard = [
            [InlineKeyboardButton("🎁 Daily Reward", callback_data="daily_reward")],
            [InlineKeyboardButton("📊 Leaderboard", callback_data="menu_leaderboard")],
            [InlineKeyboardButton("🔙 Back", callback_data="menu_main")]
        ]
        
        await query.edit_message_text(
            profile,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    # ============ DAILY REWARD ============
    
    async def daily_reward(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Claim daily reward"""
        query = update.callback_query
        await query.answer()
        
        user = update.effective_user
        db_user = self.db.get_user(user.id)
        
        if not db_user:
            await query.edit_message_text("❌ User not found")
            return
        
        # Check if already claimed today
        last_daily = db_user.get('last_daily')
        if last_daily:
            try:
                last_date = datetime.fromisoformat(last_daily).date()
                if last_date == datetime.utcnow().date():
                    await query.edit_message_text(
                        "⏳ You already claimed today's reward!\nCome back tomorrow.",
                        reply_markup=InlineKeyboardMarkup([[
                            InlineKeyboardButton("🔙 Back", callback_data="menu_profile")
                        ]])
                    )
                    return
            except:
                pass
        
        # Calculate reward
        streak = db_user.get('daily_streak', 0) + 1
        bonus = min(streak // 7 + 1, 5)
        reward = 10 * bonus
        
        # Update user
        self.db.update_user(
            user.id,
            daily_streak=streak,
            last_daily=datetime.utcnow().isoformat()
        )
        self.db.add_xp(user.id, reward)
        
        if streak >= 7:
            self.db.add_achievement(user.id, "Streak Master", "7-day daily streak!", "🔥")
        
        await query.edit_message_text(
            f"🎁 *Daily Reward Claimed!*\n\n"
            f"🔥 Streak: {streak} days\n"
            f"⭐ Bonus: {bonus}x\n"
            f"✨ XP Earned: +{reward}\n\n"
            f"{'🎉 Amazing streak! Keep it up!' if streak >= 7 else 'Come back tomorrow for more!'}",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 Back", callback_data="menu_profile")
            ]])
        )
    
    # ============ LEADERBOARD ============
    
    async def menu_leaderboard(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show leaderboard"""
        query = update.callback_query
        await query.answer()
        
        top_users = self.db.execute(
            "SELECT first_name, level, xp FROM users ORDER BY xp DESC LIMIT 10"
        )
        
        if not top_users:
            await query.edit_message_text("No users yet!")
            return
        
        lb = "🏆 *Leaderboard*\n\n"
        for i, user in enumerate(top_users, 1):
            medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else f"{i}."
            lb += f"{medal} {user[0] or 'User'} - Level {user[1]} ({user[2]} XP)\n"
        
        await query.edit_message_text(
            lb,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 Back", callback_data="menu_profile")
            ]])
        )
    
    # ============ HELP ============
    
    async def menu_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show help menu"""
        query = update.callback_query
        await query.answer()
        
        help_text = """
📖 *Help & Commands*

🤖 *Characters:*
• Friendly - Casual conversation
• Study - Homework & learning
• Motivation - Inspiration & goals
• Funny - Humor & entertainment
• Romantic - Warm & caring
• Professional - Career & business

📚 *Study Features:*
• 7 Subjects (Math, Physics, Chemistry, Biology, English, CS, GK)
• Quizzes with XP rewards
• Study notes
• Homework help

🏆 *Rewards:*
• XP for every message
• Level up system
• Daily streak bonus
• Achievements
• Leaderboard

💡 *Tips:*
• Use /start to restart
• Change characters anytime
• Claim daily reward for bonus XP

Made with ❤️ by AI Character Bot
        """
        
        await query.edit_message_text(
            help_text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 Back", callback_data="menu_main")
            ]])
        )
    
    # ============ MAIN MENU ============
    
    async def menu_main(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show main menu"""
        query = update.callback_query
        await query.answer()
        
        keyboard = [
            [InlineKeyboardButton("🤗 Friendly", callback_data="char_friendly"),
             InlineKeyboardButton("📚 Study", callback_data="char_study")],
            [InlineKeyboardButton("💪 Motivation", callback_data="char_motivation"),
             InlineKeyboardButton("😂 Funny", callback_data="char_funny")],
            [InlineKeyboardButton("❤️ Romantic", callback_data="char_romantic"),
             InlineKeyboardButton("💼 Professional", callback_data="char_professional")],
            [InlineKeyboardButton("📝 Study Menu", callback_data="menu_study")],
            [InlineKeyboardButton("🏆 My Profile", callback_data="menu_profile")],
            [InlineKeyboardButton("ℹ️ Help", callback_data="menu_help")]
        ]
        
        await query.edit_message_text(
            "🤖 *AI Character Bot*\n\n"
            "Choose a character or feature:",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

# ============================================
# MAIN BOT
# ============================================

def main():
    """Start the bot"""
    
    print("=" * 60)
    print("🤖 AI CHARACTER BOT")
    print("=" * 60)
    
    # Check keys
    if not BOT_TOKEN or BOT_TOKEN == "7462871982:AAGFm3oqWmTHuZ7WHNOBABv2AG2lMZy1LX4":
        print("❌ ERROR: BOT_TOKEN set nahi hai!")
        print("📝 Code mein BOT_TOKEN change karo")
        print("🔗 https://t.me/BotFather")
        print("=" * 60)
        return
    
    if not OPENROUTER_API_KEY or OPENROUTER_API_KEY.startswith("sk-or-v1-xxxx"):
        print("⚠️ WARNING: OPENROUTER_API_KEY set nahi hai!")
        print("📝 Code mein OPENROUTER_API_KEY change karo")
        print("🔗 https://openrouter.ai")
        print("=" * 60)
    
    print(f"✅ Bot Token: {BOT_TOKEN[:10]}...")
    print(f"✅ API Key: {OPENROUTER_API_KEY[:15]}...")
    print(f"✅ Model: {DEFAULT_MODEL}")
    print(f"✅ Characters: {len(CHARACTERS)}")
    print(f"✅ Subjects: {len(SUBJECTS)}")
    print("=" * 60)
    print("🚀 Bot starting...")
    print("📱 Send /start to your bot on Telegram")
    print("=" * 60)
    
    # Create handlers
    handlers = BotHandlers()
    
    # Create application
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Add command handlers
    application.add_handler(CommandHandler("start", handlers.start))
    
    # Add message handler
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handlers.handle_message))
    
    # Add callback handlers
    application.add_handler(CallbackQueryHandler(handlers.menu_main, pattern="^menu_main$"))
    application.add_handler(CallbackQueryHandler(handlers.menu_characters, pattern="^menu_characters$"))
    application.add_handler(CallbackQueryHandler(handlers.menu_study, pattern="^menu_study$"))
    application.add_handler(CallbackQueryHandler(handlers.menu_quiz, pattern="^menu_quiz$"))
    application.add_handler(CallbackQueryHandler(handlers.menu_notes, pattern="^menu_notes$"))
    application.add_handler(CallbackQueryHandler(handlers.menu_profile, pattern="^menu_profile$"))
    application.add_handler(CallbackQueryHandler(handlers.menu_help, pattern="^menu_help$"))
    application.add_handler(CallbackQueryHandler(handlers.menu_leaderboard, pattern="^menu_leaderboard$"))
    
    application.add_handler(CallbackQueryHandler(handlers.select_character, pattern="^char_"))
    application.add_handler(CallbackQueryHandler(handlers.study_subject, pattern="^study_"))
    application.add_handler(CallbackQueryHandler(handlers.start_quiz, pattern="^quiz_"))
    application.add_handler(CallbackQueryHandler(handlers.quiz_answer, pattern="^quiz_ans_"))
    application.add_handler(CallbackQueryHandler(handlers.quiz_next, pattern="^quiz_next$"))
    application.add_handler(CallbackQueryHandler(handlers.get_notes, pattern="^notes_"))
    application.add_handler(CallbackQueryHandler(handlers.daily_reward, pattern="^daily_reward$"))
    
    # Start bot
    print("✅ Bot is running! Press Ctrl+C to stop.")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()