# Skill: telnyx-telephony (TX-1/3/4, SE-2)

Telnyx edge — Call Control, SIP, signed webhooks. Use the **Telnyx MCP** for everything provisioning/
call-control/webhook; do not hand-roll API payloads.

- **TX-1 Call Control:** answer dial-in, route, transfer/bridge, gather; emit call events.
- **TX-3 GPU edge:** denoise + early VAD before media leaves the edge (protects the latency budget).
- **TX-4 SIP bridge:** SIP → WebRTC into the LiveKit room.
- **SE-2 webhooks:** receive signed Telnyx call-event webhooks; **verify every signature**; reject on
  mismatch. Webhook payload shapes come from `alchemist_contracts`.
- Numbers/trunks are tenant-scoped; record the DID↔tenant mapping.
