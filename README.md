# Deepak GPT – AI Coding Assistant

**Deepak GPT is an AI-powered coding assistant built by Deepak S. to help developers generate, debug, explain, optimize, and convert code using AI.**

Deepak GPT is a developer-focused AI application featuring a React + TypeScript frontend, FastAPI backend, and Groq-powered AI inference.

🌐 **Official Website:** https://deepak-gpt-livid.vercel.app/

📦 **GitHub Repository:** https://github.com/Deepak-1006S/Deepak-GPT

🔗 **Backend API:** https://deepak-gpt-onot.onrender.com

---

## ✨ Features

- **AI Code Generation** – Generate code from natural-language instructions.
- **Code Debugging** – Identify errors and get suggestions to fix them.
- **Code Explanation** – Understand code logic and programming concepts.
- **Code Optimization** – Improve readability and efficiency.
- **Code Conversion** – Convert code between supported programming languages.
- **Streaming Responses** – Receive AI responses progressively using Server-Sent Events (SSE).
- **Conversation History** – Maintain context across chat messages.
- **Multiple Programming Languages** – Work with languages such as Python, JavaScript, TypeScript, Java, C, C++, PHP, and SQL.
- **Configurable AI Provider** – Use an OpenAI-compatible API configuration with Groq.

## 🧠 AI Model

Deepak GPT uses Groq for AI inference.

| Component | Technology |
|---|---|
| AI Provider | Groq |
| AI Model | `openai/gpt-oss-120b` |
| API Compatibility | OpenAI-compatible API |
| Streaming | Server-Sent Events |

The model can be changed through environment configuration.

## 🛠️ Tech Stack

### Frontend
- React
- TypeScript
- Vite
- CSS

### Backend
- Python
- FastAPI
- Pydantic
- OpenAI-compatible API integration

### AI
- Groq API
- GPT-OSS 120B

### Deployment
- Vercel – Frontend
- Render – Backend
- GitHub – Version Control

## 📁 Project Structure

```text
Deepak-GPT/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   └── services/
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── index.html
│
├── .gitignore
└── README.md
```

*The structure above is illustrative; adjust it to match the actual repository.*

## 🚀 Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/Deepak-1006S/Deepak-GPT.git
cd Deepak-GPT
```

### 2. Backend setup

```bash
cd backend
python -m venv venv
```

Activate the virtual environment.

**Windows PowerShell:**

```powershell
.\venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create a `.env` file inside the backend directory:

```env
AI_PROVIDER=groq
AI_MODEL=openai/gpt-oss-120b
AI_API_KEY=your_groq_api_key
AI_BASE_URL=https://api.groq.com/openai/v1
AI_TIMEOUT_SECONDS=60
MAX_MESSAGE_CHARS=10000
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

Start the backend using your project's configured FastAPI entry point. For example, if the application object is `app` in `app.main`:

```bash
uvicorn app.main:app --reload
```

Backend health check:

```text
http://localhost:8000/api/health
```

### 3. Frontend setup

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open:

```text
http://localhost:5173
```

*Use the actual scripts and entry-point names defined in your project if they differ.*

## 🔌 API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/health` | Backend health check |
| POST | `/api/chat/stream` | Stream AI chat responses |

## 🔐 Environment Variables

| Variable | Description |
|---|---|
| `AI_PROVIDER` | AI provider selection |
| `AI_MODEL` | Configured AI model |
| `AI_API_KEY` | Provider API key |
| `AI_BASE_URL` | Provider API base URL |
| `AI_TIMEOUT_SECONDS` | AI request timeout |
| `MAX_MESSAGE_CHARS` | Maximum message length |
| `CORS_ORIGINS` | Allowed frontend origins |

**Security:** Never commit `.env` files or expose API keys in frontend code. Configure production secrets through your hosting provider's environment settings.

## 🧪 Testing

Run backend tests:

```bash
pytest
```

Frontend validation:

```bash
npm run lint
npm run build
```

## 🌍 Deployment

| Service | Platform |
|---|---|
| Frontend | Vercel |
| Backend | Render |
| AI Inference | Groq |

Live application: https://deepak-gpt-livid.vercel.app

## 🗺️ Future Improvements

- In-app code execution using a secure sandbox.
- Improved syntax highlighting and code formatting.
- More AI model/provider options.
- Better conversation management.
- Enhanced developer productivity tools.

## 👨‍💻 Author

**Deepak S.**

BCA Student | Aspiring Software Engineer | Full-Stack Developer

- GitHub: https://github.com/Deepak-1006S
- LinkedIn: https://linkedin.com/in/deepak-s1006
- Portfolio: https://deepak-portfolio-06.vercel.app/

---

⭐ If you find Deepak GPT useful, consider giving the repository a star!

**Built with curiosity, code, and AI.** 🚀
