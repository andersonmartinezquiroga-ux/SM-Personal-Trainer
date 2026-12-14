"""Offline WORK 058 routing factory for Core and LabService.

Only a trusted caller can inject a local Ollama transport. Remote providers
are protocol fixtures: never read environment keys or open network sockets.
No browser payload may configure this factory or its allowlist.
"""
from urllib.parse import urlsplit

from acceptance_qwen_session_stability import EXPECTED_DIGEST, MODEL
from core import Adapter, Core
from local_chat import make_chat
from providers import build_core, select_models

PROVIDERS = frozenset({'groq', 'cloudflare'})


class EngineFactory:
    def __init__(self, *, local_send=None, fixture=None, allowed=frozenset(),
                 daily_limit=12, max_attempts=3):
        if type(allowed) is not frozenset or not allowed <= PROVIDERS:
            raise ValueError('invalid provider allowlist')
        if type(max_attempts) is not int or not 1 <= max_attempts <= 4:
            raise ValueError('invalid attempt budget')
        if type(daily_limit) is not int or not 1 <= daily_limit <= 1000:
            raise ValueError('invalid daily budget')
        self.local_send, self.fixture = local_send, fixture
        self.allowed, self.daily, self.maximum = allowed, daily_limit, max_attempts

    def __call__(self, prompt, quota, *, free_only_verified=frozenset()):
        if type(prompt) is not str or not 1 <= len(prompt.strip()) or len(prompt) > 1500:
            raise ValueError('invalid task')
        if type(free_only_verified) is not frozenset:
            raise ValueError('invalid verification')
        enabled = self.allowed & free_only_verified
        if self.fixture is None:
            enabled = frozenset()

        def fixture_send(url, unused, payload):
            host = urlsplit(url).hostname
            provider = {'api.groq.com':'groq', 'api.cloudflare.com':'cloudflare'}[host]
            if provider not in enabled:
                raise PermissionError('blocked provider')
            response = self.fixture(provider, payload)
            if (response.get('model') != payload['model'] or
                    response['choices'][0].get('finish_reason') != 'stop'):
                raise ValueError('unconfirmed response identity or incomplete output')
            return response

        remote = build_core(prompt, quota, env={
            'GROQ_API_KEY':'fixture', 'CLOUDFLARE_API_TOKEN':'fixture',
            'CLOUDFLARE_ACCOUNT_ID':'0'*32,
        }, free_only_verified=enabled, send=fixture_send).adapters
        # Try the same model size at another allowed provider before switching.
        primary = select_models(prompt)[0]
        remote = sorted(remote, key=lambda a: not a.name.endswith(primary))
        candidates = []
        if self.local_send is not None:
            def pinned(path, payload=None):
                response = self.local_send(path, payload)
                if path == '/api/tags':
                    matches = [m for m in response['models'] if m.get('name') == MODEL]
                    if len(matches) != 1 or matches[0].get('digest') != EXPECTED_DIGEST:
                        raise ValueError('invalid local model identity')
                return response

            def invoke(roles, text):
                return make_chat(MODEL, send=pinned)('Perfil: '+roles+'\n'+text)['answer']

            candidates.append(Adapter('local:'+MODEL, invoke, True, False))
        candidates.extend(remote)

        def limited(adapter):
            def call(roles, text):
                if not quota.reserve('work058:shared', self.daily):
                    raise RuntimeError('shared quota exhausted')
                return adapter.invoke(roles, text)
            return Adapter(adapter.name, call, adapter.verified_free, adapter.external)
        return Core([limited(a) for a in candidates], max_calls=self.maximum)

    def answer(self, prompt, quota, *, app='ia360', private=True, allow_external=False,
               free_only_verified=frozenset()):
        if type(private) is not bool or type(allow_external) is not bool:
            raise ValueError('boolean choices required')
        core = self(prompt, quota, free_only_verified=free_only_verified)
        return core.answer(prompt, app, private=private, allow_external=allow_external)
