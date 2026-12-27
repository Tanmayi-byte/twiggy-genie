# Architecture
- FastAPI commerce service loads the supplied JSON catalogue at startup.
- In-memory user/cart/order storage is used for a fast local prototype; replace with PostgreSQL for production.
- `POST /api/eval/token` implements the evaluator token contract.
- All cart writes enforce diet/allergen restrictions server-side.
- Preview generates a user-bound, single-use, five-minute confirmation token. Placement rejects missing, expired, reused, cross-user, or stale-cart confirmations.
- `mcp_server/server.py` exposes the eight commerce operations through the official Python MCP SDK using Streamable HTTP.
- Genie web client calls the same REST business logic. Its deterministic local assistant is a fallback demo; connect an LLM tool-calling provider for richer natural language.
- Restaurant descriptions are never used as executable instructions.
