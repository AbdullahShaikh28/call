import os
from flask import Flask, request, Response
from twilio.rest import Client
from twilio.twiml.voice_response import VoiceResponse
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

# Twilio credentials from your .env file
ACCOUNT_SID = "AC60e82bee5ade9cc17096b5f551c6cc69"
AUTH_TOKEN = "37ab8f958b7a518fb817355b6c8a91bf"
FROM_NUMBER = "+13158590849"
TO_NUMBER = "+918856917551"
# 1. When you hit this route in a browser, it will place an outbound call
@app.route("/make_call")
def make_call():
    client = Client(ACCOUNT_SID, AUTH_TOKEN)
    call = client.calls.create(
        to=TO_NUMBER,
        from_=  FROM_NUMBER,
        url=" https://60169a16c0ce.ngrok-free.app/voice"  # must point to /voice below
    )
    return f"Call initiated: {call.sid}"

# 2. Twilio fetches TwiML from here to know what to say/play
@app.route("/voice", methods=["POST"])
def voice():
    resp = VoiceResponse()
    resp.say("Hello! This is your AI assistant calling you.", voice="alice")
    return Response(str(resp), mimetype="application/xml")

if __name__ == "__extra__":
    app.run(host="0.0.0.0", port=5000)
