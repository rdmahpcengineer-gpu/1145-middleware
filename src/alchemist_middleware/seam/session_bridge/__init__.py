"""SE-1 — the session bridge: one bidirectional stream per call, correlated by (tenant_id, call_id).
Utterances + events up; reply-text + events down. No AppSync, ever.

Forked from sample-voice-agent-on-aws AgentCore session client.
"""

from alchemist_middleware.seam.session_bridge.bridge import Se1SessionBridge

__all__ = ["Se1SessionBridge"]
