"""Explicit private motor routing; adapters are injected, never constructed here.
No credential handling, provider discovery, billing enablement, or fallback.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class TrustedAgeGate:
    """Server-created assertion. Never construct from a browser-supplied boolean."""
    verified_18_plus: bool
    issuer: str

    def valid(self):
        return self.verified_18_plus is True and isinstance(self.issuer, str) and self.issuer.startswith("trusted-server:")


def select_qwen_local(adapters):
    """Return only verified local Qwen adapters; never choose external providers."""
    selected = [
        adapter for adapter in adapters
        if getattr(adapter, "external", True) is False
        and getattr(adapter, "verified_free", False) is True
        and str(getattr(adapter, "name", "")).lower().startswith("local:")
        and "qwen" in str(getattr(adapter, "name", "")).lower()
    ]
    return tuple(selected[:1])


def invoke_qwen_local_once(adapters, role, prompt):
    """One local Qwen attempt. No remote fallback, retries, or credential access."""
    candidates = select_qwen_local(adapters)
    if not candidates:
        return {"status": "blocked", "reason": "verified_local_qwen_unavailable", "attempts": 0}
    try:
        text = candidates[0].invoke(role, prompt)
    except Exception:
        return {"status": "failed", "reason": "local_qwen_failed_no_fallback", "attempts": 1}
    if not isinstance(text, str) or not text.strip():
        return {"status": "failed", "reason": "empty_local_response_no_fallback", "attempts": 1}
    return {"status": "ok", "provider": "qwen-local", "text": text, "attempts": 1, "external": False}


def invoke_existing_gemini_synthetic_once(adapter, prompt, age_gate, *, free_verified):
    """Call an already-mounted Gemini synthetic adapter once; never instantiate one."""
    if not isinstance(prompt, str) or prompt != "Responde solamente: prueba sintética Gemini gratuita.":
        return {"status": "blocked", "reason": "synthetic_prompt_not_allowlisted", "attempts": 0}
    if not isinstance(age_gate, TrustedAgeGate) or not age_gate.valid():
        return {"status": "blocked", "reason": "trusted_18_plus_gate_required", "attempts": 0}
    if free_verified is not True:
        return {"status": "blocked", "reason": "free_tier_not_verified", "attempts": 0}
    if adapter is None or "gemini" not in str(getattr(adapter, "name", "")).lower():
        return {"status": "blocked", "reason": "existing_gemini_adapter_not_found", "attempts": 0}
    if getattr(adapter, "verified_free", False) is not True:
        return {"status": "blocked", "reason": "adapter_not_verified_free", "attempts": 0}
    try:
        text = adapter.invoke("comunicador", prompt)
    except Exception:
        return {"status": "failed", "reason": "gemini_synthetic_failed_no_fallback", "attempts": 1}
    if not isinstance(text, str) or not text.strip():
        return {"status": "failed", "reason": "empty_gemini_response_no_fallback", "attempts": 1}
    return {"status": "ok", "provider": "gemini-synthetic", "text": text, "attempts": 1, "external": bool(getattr(adapter, "external", True))}
