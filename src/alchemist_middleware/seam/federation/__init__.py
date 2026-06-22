"""SE-3 — federation: short-lived scoped STS creds for the edge. No long-lived keys.

Forked from agentcore-samples Identity (Cognito/STS) integration.
"""

from alchemist_middleware.seam.federation.federation import Federation, ScopedCreds

__all__ = ["Federation", "ScopedCreds"]
