import asyncio
import base64
import json
import os
import threading

import websockets
from flask import Flask, Response
from twilio.rest import Client
from dotenv import load_dotenv

load_dotenv()

# -------- CONFIG --------
ACCOUNT_SID = "AC60e82bee5ade9cc17096b5f551c6cc69"
AUTH_TOKEN = "37ab8f958b7a518fb817355b6c8a91bf"
FROM_NUMBER = "+13158590849"
TO_NUMBER = "+918856917551"
DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY")
if not DEEPGRAM_API_KEY:
    raise RuntimeError("DEEPGRAM_API_KEY not found in environment variables.")

# Public ngrok URL of this machine (fill in after you start ngrok)
PUBLIC_WS_URL = "wss://abcd1234.ngrok-free.app"  # replace with your ngrok https->ws URL
PUBLIC_HTTP_URL = "https://abcd1234.ngrok-free.app"  # same ngrok for HTTP

# ---------------- Flask TwiML app ----------------
flask_app = Flask(__name__)

@flask_app.route("/twiml", methods=["GET", "POST"])
def twiml():
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Start>
    <Stream url="{PUBLIC_WS_URL}" />
  </Start>
  <Say>Connecting you to Dr. Sarah now.</Say>
</Response>"""
    return Response(twiml, mimetype="text/xml")

def run_flask():
    flask_app.run(host="0.0.0.0", port=8080)

# ---------------- Deepgram Connect ----------------
async def sts_connect():
    url = "wss://agent.deepgram.com/v1/agent/converse"
    headers = [("Authorization", f"Token {DEEPGRAM_API_KEY}")]
    return await websockets.connect(url, extra_headers=headers)

def load_config():
    with open("config.json", "r") as f:
        return json.load(f)

async def handle_barge_in(decoded, twilio_ws, streamsid):
    if decoded.get("type") == "UserStartedSpeaking":
        clear_message = {"streamSid": streamsid}
        await twilio_ws.send(json.dumps(clear_message))

async def handle_text_message(decoded, twilio_ws, streamsid):
    await handle_barge_in(decoded, twilio_ws, streamsid)

async def sts_sender(sts_ws, audio_queue):
    while True:
        chunk = await audio_queue.get()
        await sts_ws.send(chunk)

async def sts_receiver(sts_ws, twilio_ws, streamsid_queue):
    streamsid = await streamsid_queue.get()
    async for message in sts_ws:
        if isinstance(message, str):
            decoded = json.loads(message)
            print("Deepgram:", decoded)
            await handle_text_message(decoded, twilio_ws, streamsid)
            continue
        raw_mulaw = message
        media_message = {
            "event": "media",
            "streamSid": streamsid,
            "media": {"payload": base64.b64encode(raw_mulaw).decode("ascii")},
        }
        await twilio_ws.send(json.dumps(media_message))

async def twilio_receiver(twilio_ws, audio_queue, streamsid_queue):
    BUFFER_SIZE = 20 * 160
    inbuffer = bytearray()
    async for message in twilio_ws:
        data = json.loads(message)
        event = data.get("event")
        if event == "start":
            streamsid_queue.put_nowait(data["start"]["streamSid"])
            print("Got streamSid")
        elif event == "media":
            media = data["media"]
            chunk = base64.b64decode(media["payload"])
            if media.get("track") == "inbound":
                inbuffer.extend(chunk)
        elif event == "stop":
            break
        while len(inbuffer) >= BUFFER_SIZE:
            chunk = inbuffer[:BUFFER_SIZE]
            audio_queue.put_nowait(chunk)
            inbuffer = inbuffer[BUFFER_SIZE:]

async def twilio_handler(twilio_ws):
    audio_queue = asyncio.Queue()
    streamsid_queue = asyncio.Queue()
    async with await sts_connect() as sts_ws:
        config_message = load_config()
        await sts_ws.send(json.dumps(config_message))
        await asyncio.gather(
            sts_sender(sts_ws, audio_queue),
            sts_receiver(sts_ws, twilio_ws, streamsid_queue),
            twilio_receiver(twilio_ws, audio_queue, streamsid_queue),
        )

async def start_server():
    print("Server started on ws://0.0.0.0:5000")
    async with websockets.serve(twilio_handler, "0.0.0.0", 5000):
        await asyncio.Future()  # run forever

# ------------- Twilio outbound call -------------
def make_call():
    client = Client(ACCOUNT_SID, AUTH_TOKEN)
    # ngrok URL for TwiML endpoint
    twiml_url = f"{PUBLIC_HTTP_URL}/twiml"
    call = client.calls.create(to=TO_NUMBER, from_=FROM_NUMBER, url=twiml_url)
    print(f"Outbound call started: {call.sid}")

# ---------------- MAIN ----------------
if __name__ == "__main__":
    # Start Flask in separate thread
    threading.Thread(target=run_flask, daemon=True).start()

    # Make the call after short delay
    threading.Timer(5.0, make_call).start()

    # Start websocket server
    asyncio.run(start_server())
