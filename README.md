# AI Store Assistant

An AI assistant for online shops: it answers customer questions 24/7, tracks orders, handles returns and recommends products, with measured quality and cost.

| Part | Status | What it does |
|---|---|---|
| [`mcp-server/`](mcp-server/) | ✅ v0.1 | MCP server: product search, stock, order tracking, returns with policy checks |
| `agent/` | 🔜 | Customer support agent + evals (resolution rate, policy violations, cost) |
| `rag/` | 🔜 | Answers from shop policies and FAQs, with citations |
| `space/` | 🔜 | Live "Chat with the shop" demo on Hugging Face |

All data is synthetic. No real customer data is used.

## License

MIT
