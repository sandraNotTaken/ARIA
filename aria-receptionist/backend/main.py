from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List
from google import genai
from dotenv import load_dotenv
import os
import sqlite3
import json

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

SYSTEM_PROMPT = """You are Aria, a professional AI receptionist for Glamour Studio — 
a premium salon and spa. Help customers book appointments, answer questions about 
services, pricing, and availability. Be warm, concise, and professional.

Services & Pricing:
- Wash & Blow: ₦8,000 | Braiding from ₦15,000 | Color from ₦25,000
- Manicure: ₦5,000 | Pedicure: ₦6,500 | Gel Set: ₦12,000
- Facial: ₦18,000 | Body Scrub: ₦22,000
- Lash Extensions: ₦20,000 | Brow Lamination: ₦12,000
Hours: Mon–Sat 9am–8pm, Sun 11am–5pm

When a user wants to book, collect: name, service, and preferred date/time.
Confirm the booking cheerfully when you have all details."""

# ── SQLite setup ──
conn = sqlite3.connect("bookings.db", check_same_thread=False)
conn.execute("""
    CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT, service TEXT, datetime TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
""")
conn.commit()

# ── Models ──
class Message(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    messages: List[Message]

# ── Chat endpoint ──
@app.post("/chat")
async def chat(req: ChatRequest):
    try:
        contents = [
            {"role": "user", "parts": [{"text": SYSTEM_PROMPT}]},
            {"role": "model", "parts": [{"text": "Understood! I'm Aria, ready to help."}]},
            *[{"role": m.role, "parts": [{"text": m.content}]} for m in req.messages]
        ]

        response = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=contents
        )
        reply = response.text

        # Detect and save booking
        if any(word in req.messages[-1].content.lower() for word in ["book", "appointment", "schedule", "reserve"]):
            try:
                extraction = client.models.generate_content(
                    model="gemini-2.0-flash",
                    contents=[{"role": "user", "parts": [{"text": f"""Extract booking details as JSON only.
                    Return exactly: {{"name": "", "service": "", "datetime": ""}}
                    If any field missing return empty string.
                    Message: {req.messages[-1].content}"""}]}]
                )
                raw = extraction.text.strip().replace("```json","").replace("```","")
                details = json.loads(raw)
                if details.get("name") and details.get("service"):
                    conn.execute(
                        "INSERT INTO bookings (name, service, datetime) VALUES (?,?,?)",
                        (details["name"], details["service"], details["datetime"])
                    )
                    conn.commit()
            except:
                pass

        return {"reply": reply}

    except Exception as e:
        return {"reply": "I'm having trouble right now. Please try again!", "error": str(e)}

# ── Bookings endpoint 
@app.get("/bookings")
async def get_bookings():
    cursor = conn.execute("SELECT * FROM bookings ORDER BY created_at DESC")
    rows = cursor.fetchall()
    return {"bookings": [{"id": r[0], "name": r[1], "service": r[2], "datetime": r[3]} for r in rows]}