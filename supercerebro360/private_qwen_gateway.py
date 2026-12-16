"""Opt-in lab composition. One local adapter per role, no cloud fallback."""
import os
import re

from core import Core
from gateway import Gateway
from private_motor_route import select_qwen_local
from providers import build_core, transport
from service import LabService


def build_private_gateway(db_path, credentials, *, env=None, send=transport):
    """Reuse LabService memory, role coordination and quota with local Qwen only."""
    source = os.environ if env is None else env
    model = source.get("SJM_LOCAL_QWEN_MODEL", "")
    # Match the model basename, never an arbitrary namespace or a cloud tag.
    if not isinstance(model, str) or not re.fullmatch(
        r"(?:[\w.-]+/)*qwen(?:[0-9._:-][a-z0-9._:-]*)?", model, re.I | re.ASCII
    ) or "cloud" in model.lower():
        raise ValueError("local Qwen model required")

    def local_factory(prompt, quota, *, free_only_verified):
        core = build_core(prompt, quota, env={"SJM_LOCAL_QWEN_MODEL": model},
                          send=send, free_only_verified=frozenset())
        return Core(select_qwen_local(core.adapters), max_calls=1)

    return Gateway(LabService(db_path, factory=local_factory), credentials)
