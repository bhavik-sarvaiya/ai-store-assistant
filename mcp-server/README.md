# Store MCP Server

**Problem:** Small online shops answer the same questions all day: *"Where's my order?"*, *"Is this in stock?"*, *"Can I return this?"*
**Solution:** An MCP server that gives an AI assistant (Claude or any MCP client) safe, real access to the shop, so it answers from live data instead of guessing.

> Ask Claude: *"Where's my order #1042?"* and it really checks, after verifying the customer.

<!-- TODO: add demo GIF here: docs/demo.gif -->

## Tools

| Tool | What it does | Safety rules |
|---|---|---|
| `search_products` | Keyword search with filters: category, max price (₹), returnable only, in stock only | Read-only |
| `check_stock` | Availability of one product (`in_stock` / `low_stock` / `out_of_stock`) | Read-only |
| `get_order_status` | Status, items, courier, tracking number, expected delivery, return window | Needs order number **and** last 4 digits of the phone number |
| `create_return` | Creates a return request with pickup | Only delivered orders, within 7 days, returnable categories, no double returns |

## Architecture

```mermaid
flowchart LR
    U[Customer] --> C[Claude / any MCP client]
    C -- MCP over stdio --> S[server.py<br/>tool definitions]
    S --> L[store.py<br/>business rules + validation]
    L --> D[(SQLite<br/>demo shop)]
```

- `server.py`: thin MCP layer (tool names, descriptions, input schemas, annotations).
- `store.py`: all business rules. No MCP code, so it is tested directly and reused by the support agent.
- `seed.py`: creates the demo shop: 36 products in 6 categories, 40 customers, 150 orders, all synthetic.

## Quick start

Needs [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/<your-username>/ai-store-assistant
cd ai-store-assistant/mcp-server
uv run pytest            # 22 tests
uv run store-mcp         # starts the server on stdio
```

The demo database is created on first start at `~/.store-mcp/store.db` (override with `STORE_DB_PATH`).
Re-create it with fresh dates: `uv run store-mcp --reset-db`.

### Use it in Claude Desktop

Add this to `claude_desktop_config.json` (Settings → Developer → Edit Config), then restart Claude Desktop:

```json
{
  "mcpServers": {
    "store": {
      "command": "uv",
      "args": ["--directory", "C:/path/to/ai-store-assistant/mcp-server", "run", "store-mcp"]
    }
  }
}
```

### Use it in Claude Code

```bash
claude mcp add store -- uv --directory /path/to/ai-store-assistant/mcp-server run store-mcp
```

### Try these

| Ask | Demo data |
|---|---|
| "Where's my order 1042?" | Phone last 4 digits: `1042` (shipped) |
| "I want to return the kurta from order 1043, it doesn't fit." | Delivered 2 days ago: return allowed |
| "Return the sneakers from order 1044." | Delivered 15 days ago: refused, window closed |
| "Find me running shoes under ₹3000 that I can return." | Search with filters |

## Design decisions

- **Customer verification before any order data.** Order number + last 4 phone digits. A wrong phone and a missing order give the *same* error, so nobody can discover which order numbers exist.
- **No personal data in responses.** Only the customer's first name is returned, never the phone number or city.
- **Policy is enforced in code, not in the prompt.** The model cannot "be convinced" to accept a return after 7 days: `create_return` refuses it.
- **Errors the model can explain.** Policy and validation errors are raised as MCP `ToolError`, so the assistant gets a clear reason it can tell the customer. Unexpected crashes stay hidden (MCP 2.x default).
- **Tool annotations.** Read-only tools are marked `read_only_hint`, so clients can auto-approve them and ask before `create_return`.
- **Fixed demo orders** (1042–1044) with dates relative to today, so the demo always works.

## Limitations (v0.1)

- Keyword search, not semantic search (semantic search comes in the RAG part of this project).
- SQLite, single shop, synthetic data. No payments or real couriers.
- Phone-digit verification is a demo; a real shop should use an OTP or a signed-in session.

## Roadmap

- [ ] Support agent with evals that reuses these tools
- [ ] RAG over shop policies and FAQs
- [ ] Live demo on Hugging Face Spaces

## License

MIT
