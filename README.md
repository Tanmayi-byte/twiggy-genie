# Twiggy Genie — local demo

## Run on Windows (VS Code)
1. Install Python 3.11+.
2. Open this folder in VS Code.
3. Open Terminal and run:
   ```powershell
   cd backend
   py -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   uvicorn main:app --reload
   ```
4. Open http://127.0.0.1:8000/docs for API docs.
5. In another terminal, from the project root run:
   ```powershell
   cd frontend
   py -m http.server 5500
   ```
6. Open http://127.0.0.1:5500

## Test token contract
POST `http://127.0.0.1:8000/api/eval/token`
JSON:
`{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}`
Returns `{"token":"..."}`. Send it as `Authorization: Bearer <token>`.

## MCP server
In another terminal:
```powershell
cd mcp_server
py -m pip install -r ../backend/requirements.txt
py server.py
```
MCP Streamable HTTP server listens on port 8001. Configure MCP client URL as `http://localhost:8001/mcp` and pass `Authorization: Bearer <token>`.

## Evaluation
With API server running, open a terminal:
```powershell
cd evaluations
py -m pip install requests
py evaluate.py
```
This is a deterministic API smoke-evaluation, not a claim of LLM agent quality.

## Included
Dataset has 120 restaurants, 3,000 dishes and 40 supplied intents. The backend loads the supplied JSON and preserves IDs.
