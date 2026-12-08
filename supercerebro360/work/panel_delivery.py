"""Compatibility adapter for structured research submissions and existing downloads."""
import json
from deliverables import read_verified


def parse_sources(value):
    return json.loads(value) if isinstance(value, str) else value


def deliver(worker, job):
    try:
        return read_verified(worker, job)
    except OSError:
        return None
