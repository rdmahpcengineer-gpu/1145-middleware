"""SE-1/SE-3 — the versioned seam to AWS.

One-way rule: the seam EMITS to AWS (utterances + call events) and RECEIVES reply-text. It does
**not** push AppSync and contains no AppSync client. Live-panel updates are the backend's job,
produced from this SE-1 stream (constitution + se1-session-bridge skill).
"""
