"""Credential references only. Trusted adapters, never AI tools, may resolve secrets.
Environment injection is a bootstrap backend, not encrypted persistent storage.
"""
import os
import re
from dataclasses import dataclass

@dataclass(frozen=True)
class CredentialRef:
    provider: str
    env_name: str
    scopes: frozenset[str]

class SecretBroker:
    def __init__(self, refs, permissions):
        refs=tuple(refs)
        self._refs={r.provider:r for r in refs}
        if len(self._refs)!=len(refs):
            raise ValueError("duplicate provider")
        for r in refs:
            if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}",r.provider) or not re.fullmatch(r"ICT_SECRET_[A-Z0-9_]+",r.env_name) or not r.scopes or not r.scopes <= {"market_data","account_read","inference"}:
                raise ValueError("invalid credential reference")
        self._permissions={k:frozenset(v) for k,v in permissions.items()}

    def metadata(self):
        return tuple({"provider":r.provider,"scopes":sorted(r.scopes)} for r in self._refs.values())

    def resolve(self, *, trusted_adapter, provider, scope):
        # Adapter identity must be supplied by trusted application wiring, not user or model input.
        r=self._refs.get(provider)
        if r is None or scope not in r.scopes or (provider,scope) not in self._permissions.get(trusted_adapter,()):
            raise PermissionError("credential access denied")
        value=os.environ.get(r.env_name)
        if not value or not value.strip():
            raise PermissionError("credential unavailable")
        return value
