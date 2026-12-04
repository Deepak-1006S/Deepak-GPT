# Deepak GPT

Personal React/TypeScript coding assistant with a FastAPI backend and streamed
responses from Gemini, OpenAI, or an OpenAI-compatible chat-completions provider.

## Configure the AI provider

The example is configured for Gemini. Set `AI_API_KEY` in `backend/.env` to
your Gemini API key. If `backend/.env` does not exist, copy
`backend/.env.example` to `backend/.env` first.
Never put a real key in `.env.example`; revoke and replace any key that was
previously exposed there.

For OpenAI, set `AI_PROVIDER=openai`, a model ID available to your account, and
your API key. OpenAI uses its default API base URL unless `AI_BASE_URL` is set.

For another OpenAI-compatible provider, use `AI_PROVIDER=compatible` and set
`AI_BASE_URL` to that provider's API base URL. The backend reads credentials
from its environment only; they are never sent to the frontend. The application
does not return generated code until a configured provider returns it.
Set `APP_ENV=development` in the backend environment to include field and
validation-type details in 422 responses. The default is `production`, which
keeps validation responses generic. The frontend reads the backend's configured
message and history limits from `/api/health`.

## Run locally

Start the backend from the project root:

```powershell
py -3 -m pip install -r backend\requirements.txt
py -3 -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In another terminal, start the frontend:

```powershell
cd frontend
npm install
npm run dev
```

The frontend defaults to `http://127.0.0.1:8000` for the backend. Override it
with `VITE_API_BASE_URL` in the frontend environment if needed. The Vite
development URL is `http://localhost:5173`.

## Verify

```powershell
cd frontend
npm run build
npm run lint
cd ..
py -3 -m unittest backend.tests.test_chat_stream -v
```
