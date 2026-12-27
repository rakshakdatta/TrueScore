# Official documentation checked

- [OpenRouter limits](https://openrouter.ai/docs/api_reference/limits) and [chat completions](https://openrouter.ai/docs/api/api-reference/chat/create-a-chat-completion)
- [Python 3.12 virtual environments](https://docs.python.org/3.12/library/venv.html)
- [HTTPX](https://www.python-httpx.org/quickstart/)
- [Pydantic models](https://docs.pydantic.dev/latest/concepts/models/)
- [Psycopg installation](https://www.psycopg.org/psycopg3/docs/basic/install.html) and [usage](https://www.psycopg.org/psycopg3/docs/basic/usage.html)
- [Official PostgreSQL Docker image](https://hub.docker.com/_/postgres)
- [FastAPI background tasks](https://fastapi.tiangolo.com/tutorial/background-tasks/)
- [Uvicorn settings](https://uvicorn.dev/settings/)
- [Streamlit API](https://docs.streamlit.io/develop/api-reference) and [AppTest](https://docs.streamlit.io/develop/api-reference/app-testing/st.testing.v1.apptest)
- [python-dotenv](https://bbc2.github.io/python-dotenv/)
- [pytest](https://docs.pytest.org/en/stable/how-to/usage.html)

Public documentation checks made no authenticated model calls. Verify current free model IDs and quotas before an approved real run.

## Approved direct Gemini extension

- [Google AI Studio key setup](https://aistudio.google.com/docs/api-key)
- [Gemini Free Tier pricing](https://aistudio.google.com/docs/pricing): Gemini 3.8 Flash and 3.5 Flash-Lite; billing tier matters.
- [generateContent REST method](https://aistudio.google.com/api-reference/generate-content/generate-content): URL, contents, generationConfig, candidates and response fields.
- [Gemini rate limits](https://aistudio.google.com/docs/rate-limits): project scope and midnight-Pacific daily reset.

The user explicitly approved Gemini as an alternative provider. The integration uses existing HTTPX and adds no package or hosted service. Live calls require a private key, confirmation of an unbilled Free Tier project and a bounded approved attempt count.
