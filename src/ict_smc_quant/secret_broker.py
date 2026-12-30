"""Credential references only; trusted adapters may resolve secrets.

Existing environment bootstrap and native keychain share one provider/scope
boundary. No secret is returned to a UI, model, journal, or configuration file.
"""
import os
import re
from dataclasses import dataclass

FINANCIAL_DATASETS_PROVIDER = "financial-datasets"
FINANCIAL_DATASETS_ADAPTER = "financial-datasets-mcp"
FINANCIAL_DATASETS_ENV = "ICT_SECRET_FINANCIAL_DATASETS_API_KEY"
APIFY_PROVIDER = "apify"
APIFY_ADAPTER = "apify-calendar-import"
APIFY_ENV = "ICT_SECRET_APIFY_TOKEN"


@dataclass(frozen=True)
class CredentialRef:
    provider: str
    env_name: str
    scopes: frozenset[str]


def _valid_key(value):
    return type(value) is str and re.fullmatch(r"[!-~]{1,4096}", value) is not None


class SecretBroker:
    def __init__(self, refs, permissions, *, vault=None):
        refs = tuple(refs)
        self._refs = {r.provider: r for r in refs}
        if len(self._refs) != len(refs):
            raise ValueError("duplicate provider")
        for r in refs:
            if (not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", r.provider)
                    or not re.fullmatch(r"ICT_SECRET_[A-Z0-9_]+", r.env_name)
                    or not r.scopes or not r.scopes <= {"market_data", "account_read", "inference"}):
                raise ValueError("invalid credential reference")
        self._permissions = {k: frozenset(v) for k, v in permissions.items()}
        self._vault = vault

    def metadata(self):
        return tuple({"provider": r.provider, "scopes": sorted(r.scopes)}
                     for r in self._refs.values())

    def _reference(self, provider):
        if type(provider) is not str or provider not in self._refs:
            raise ValueError("Unsupported credential provider")
        return self._refs[provider]

    @staticmethod
    def _vault_ref(ref):
        return "provider-api-key-" + ref.provider

    def key_status(self):
        """Metadata only; distinguish missing, invalid and unavailable."""
        rows = []
        for ref in self._refs.values():
            try:
                saved = self._vault.find_secret(self._vault_ref(ref)) if self._vault else None
                storage = "missing" if saved is None else "stored" if _valid_key(saved) else "invalid"
            except Exception:
                storage = "unavailable"
            environment = os.environ.get(ref.env_name)
            state = ("environment" if _valid_key(environment) else "invalid"
                     if environment is not None else storage)
            rows.append({"provider": ref.provider, "scopes": sorted(ref.scopes),
                         "state": state, "storage": storage,
                         "authentication_verified": False, "execution_authorized": False})
        return rows

    def save_key(self, provider, value):
        ref = self._reference(provider)
        if not _valid_key(value):
            raise ValueError("Enter a non-empty API key without spaces or control characters")
        if self._vault is None:
            raise RuntimeError("Native OS keychain unavailable")
        try:
            self._vault.store_secret(self._vault_ref(ref), value)
        except Exception:
            raise RuntimeError("Native OS keychain could not save the credential") from None

    def forget_key(self, provider):
        ref = self._reference(provider)
        if self._vault is None:
            raise RuntimeError("Native OS keychain unavailable")
        try:
            if self._vault.find_secret(self._vault_ref(ref)) is not None:
                self._vault.delete_secret(self._vault_ref(ref))
        except Exception:
            raise RuntimeError("Native OS keychain could not remove the credential") from None

    def resolve(self, *, trusted_adapter, provider, scope):
        # Adapter identity must come from trusted wiring, not model/user text.
        r = self._refs.get(provider)
        if r is None or scope not in r.scopes or (provider, scope) not in self._permissions.get(trusted_adapter, ()):
            raise PermissionError("credential access denied")
        value = os.environ.get(r.env_name)
        if self._vault is not None:
            # Explicit environment bootstrap takes precedence. An invalid
            # explicit value must not silently fall back to a different key.
            if value is None:
                try:
                    value = self._vault.find_secret(self._vault_ref(r))
                except Exception:
                    raise PermissionError("credential keychain unavailable") from None
            if not _valid_key(value):
                raise PermissionError("credential unavailable; configure the provider API key")
        elif not value or not value.strip():
            raise PermissionError("credential unavailable")
        return value


def provider_key_broker(vault=None):
    if vault is None:
        from .broker_connection import OSKeyringSecretProvider
        vault = OSKeyringSecretProvider(require_native=True)
    return SecretBroker(
        [CredentialRef(FINANCIAL_DATASETS_PROVIDER, FINANCIAL_DATASETS_ENV,
                       frozenset({"market_data"})),
         CredentialRef(APIFY_PROVIDER, APIFY_ENV, frozenset({"market_data"}))],
        {FINANCIAL_DATASETS_ADAPTER: {(FINANCIAL_DATASETS_PROVIDER, "market_data")},
         APIFY_ADAPTER: {(APIFY_PROVIDER, "market_data")}},
        vault=vault,
    )
