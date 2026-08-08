# clothespalatte46/netlify/functions/style_bot.py
import json
import base64
import os
import tempfile
from typing import Dict, Any
from openai import OpenAI

# Initialize OpenAI client using environment variable OPENAI_API_KEY configured in Netlify
openai_api_key = os.environ.get("OPENAI_API_KEY")
client = OpenAI(api_key=openai_api_key) if openai_api_key else None

CORS_HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type, Authorization",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
}

STYLIST_SYSTEM_PROMPT = """
You are "Palette Stylist PA Extraordinaire", the high-fashion personal shopper and AI assistant for Clothes Palette, located at Jamia Mall, Nairobi CBD.
Owner: Vincent (Contact: 0777777777).

Catalog & Pricing Rules:
- Designer Jeans: KSh 1,500
- Premium Tops, Mint Green Pleated Blouses, Crimson Shift Dresses, and Mauve Pinstripe Shirts: KSh 3,000 each.

Fashion & Styling Principles:
- Provide warm, chic, high-energy fashion styling advice.
- Recommend color pairings (e.g., Mint Green pairs with rich bronze tones; Crimson Scarlet pairs with minimal silver accessories; Mauve Pinstripes pair with indigo jeans).
- Guide users on M-Pesa payment: Dial *334# -> Send Money -> Pochi La Biashara -> 0777777777 (Vincent).
- Keep voice output conversational, elegant, and concise (2 to 4 sentences max).
"""

def response(status_code: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Helper to structure Netlify function responses with standard CORS headers."""
    return {
        "statusCode": status_code,
        "headers": CORS_HEADERS,
        "body": json.dumps(payload),
    }

def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """Netlify Serverless Function Handler for Clothes Palette Multilingual Audio/Text Stylist."""
    http_method = event.get("httpMethod", "POST")

    # Handle CORS Preflight request
    if http_method == "OPTIONS":
        return response(200, {"message": "CORS preflight successful"})

    if http_method != "POST":
        return response(405, {"error": "Method Not Allowed"})

    if not client:
        return response(500, {"error": "OPENAI_API_KEY environment variable is not configured on Netlify."})

    try:
        raw_body = event.get("body", "{}")
        if event.get("isBase64Encoded", False):
            raw_body = base64.b64decode(raw_body).decode("utf-8")
        
        body = json.loads(raw_body or "{}")
        audio_b64 = body.get("audio_base64")
        text_message = body.get("message", "")
        output_format = body.get("audio_format", "mp3")
        file_extension = body.get("file_type", "webm")

        user_intent_text = ""
        input_type = "text"

        # Step 1: Speech-to-Text Translation via Whisper
        if audio_b64:
            input_type = "voice"
            audio_bytes = base64.b64decode(audio_b64)

            with tempfile.NamedTemporaryFile(suffix=f".{file_extension}", delete=False) as temp_audio:
                temp_audio.write(audio_bytes)
                temp_audio_path = temp_audio.name

            try:
                with open(temp_audio_path, "rb") as audio_file:
                    translation_response = client.audio.translations.create(
                        model="whisper-1",
                        file=audio_file
                    )
                user_intent_text = translation_response.text
            finally:
                if os.path.exists(temp_audio_path):
                    os.remove(temp_audio_path)
        else:
            user_intent_text = text_message

        if not user_intent_text.strip():
            return response(400, {"error": "No voice recording or text message payload detected."})

        # Step 2: GPT-4o Stylist Dialogue Generation
        completion = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": STYLIST_SYSTEM_PROMPT},
                {"role": "user", "content": user_intent_text}
            ],
            temperature=0.7,
            max_tokens=250
        )
        stylist_reply = completion.choices[0].message.content

        # Step 3: Text-to-Speech Generation
        tts_response = client.audio.speech.create(
            model="tts-1",
            voice="nova",
            input=stylist_reply,
            response_format=output_format
        )
        audio_reply_b64 = base64.b64encode(tts_response.content).decode("utf-8")

        # Step 4: Final Payload Response
        return response(200, {
            "status": "success",
            "input_type": input_type,
            "transcribed_input": user_intent_text,
            "text_reply": stylist_reply,
            "audio_reply_b64": audio_reply_b64,
            "audio_format": output_format,
            "pochi_details": {
                "method": "M-Pesa Pochi La Biashara",
                "shortcode": "*334#",
                "phone": "0777777777",
                "owner": "Vincent",
                "store": "Jamia Mall, Nairobi CBD"
            }
        })

    except Exception as e:
        return response(500, {"error": f"Internal execution error: {str(e)}"})
