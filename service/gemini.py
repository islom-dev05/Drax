from google import genai
from google.genai import types

from prompt import SYSTEM_PROMPT, plain_text


class GeminiService:
    def __init__(self, api_key: str, text_model: str) -> None:
        self.client = genai.Client(api_key=api_key)
        self.text_model = text_model

    async def generate_text(
        self,
        history: list[types.Content],
        prompt: str,
    ) -> str:
        contents = [
            *history,
            types.Content(role="user", parts=[types.Part(text=prompt)]),
        ]
        response = await self.client.aio.models.generate_content(
            model=self.text_model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.7,
            ),
        )
        return plain_text(response.text or "")

    async def analyze_media(
        self,
        media_bytes: bytes,
        mime_type: str,
        prompt: str,
    ) -> str:
        response = await self.client.aio.models.generate_content(
            model=self.text_model,
            contents=[
                types.Part(text=prompt),
                types.Part.from_bytes(data=media_bytes, mime_type=mime_type),
            ],
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.5,
            ),
        )
        return plain_text(response.text or "")
