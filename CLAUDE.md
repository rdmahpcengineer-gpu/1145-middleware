# alchemist-middleware — Constitution (golden rules)

The real-time voice edge. Telephony + media + STT/TTS + the seam to AWS. Latency is the product.

## Golden rules
- **Latency budget:** STT ≈210ms · LLM ≈330ms · TTS ≈200ms · **e2e p95 ≤ 740ms.** Warn >800ms; route
  to a human >1200ms. Every change is measured against this.
- **No reasoning here.** Middleware moves media and bytes; all reasoning is AWS (AgentCore). VP-2 is a
  thin bridge client with no business logic.
- **Never call AppSync / CP-3.** Stream utterances + call events to AWS over SE-1; the **backend**
  turns those into AppSync `publish*` mutations. This keeps the seam one-way and the budget clean.
- **Tenant-scoped always.** One LiveKit room per call per tenant (LK-2). No cross-tenant media or state.
- **Import boundary types** from `alchemist_contracts` (Py). Never hand-declare SE-1 shapes.
- **MCP-first:** use the **Telnyx MCP** for provisioning, call control, and webhooks. Prefer it over
  guessing API shapes.
- **Secrets:** only short-lived scoped STS creds in the container (via SE-3). Verify every Telnyx
  webhook signature (SE-2).
