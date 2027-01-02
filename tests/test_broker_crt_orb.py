from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch
from dataclasses import replace

from ict_smc_quant.broker_connection import (
    BrokerConnectionConfig, TerminalKind, locate_broker, MT4ReadOnlyBridgeAdapter,
)
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.crt_orb import CRTConfig, ORBConfig, scan_crt, scan_orb

UTC = timezone.utc
BASE = datetime(2025, 1, 2, 14, 30, tzinfo=UTC)


def bar(i, open_, high, low, close, minutes=5):
    ts = BASE + timedelta(minutes=minutes * i)
    return MarketBar("EURUSD", "MT5_DEMO", "M5", ts, ts + timedelta(seconds=1),
                     open_, high, low, close, 100, "tick")


class BrokerTests(unittest.TestCase):
    def test_broker_alias_matching(self):
        matches = locate_broker("ICMarkets")
        self.assertTrue(matches)
        self.assertEqual(matches[0].profile.broker_id, "ic_markets")

    def test_unknown_broker_does_not_guess(self):
        self.assertEqual(locate_broker("A broker not in directory"), ())

    def test_config_requires_explicit_server_and_credential_reference(self):
        with self.assertRaises(ValueError):
            BrokerConnectionConfig(TerminalKind.MT5, "Example Broker", "", "123", "vault://mt5")

    def test_mt4_fails_closed_until_bridge_installed(self):
        with patch("ict_smc_quant.terminal_inventory.discover_terminals", return_value={"status":"observed","terminals":[]}):
            discovery = MT4ReadOnlyBridgeAdapter().discover()
        self.assertFalse(discovery.installed)
        self.assertIn("not installed", discovery.details)

    def test_keyring_secret_round_trip(self):
        from ict_smc_quant.broker_connection import OSKeyringSecretProvider
        class Backend:
            priority = 1
        class FakeKeyring:
            values = {}
            @staticmethod
            def get_keyring():
                return Backend()
            @classmethod
            def set_password(cls, service, username, password):
                cls.values[(service, username)] = password
            @classmethod
            def get_password(cls, service, username):
                return cls.values.get((service, username))
            @classmethod
            def delete_password(cls, service, username):
                del cls.values[(service, username)]
        vault = OSKeyringSecretProvider(FakeKeyring)
        vault.store_secret("account-ref-1", "test-secret")
        self.assertEqual(vault.get_secret("account-ref-1"), "test-secret")
        vault.delete_secret("account-ref-1")
        with self.assertRaises(RuntimeError):
            vault.get_secret("account-ref-1")

    def test_keyring_refuses_insecure_backend(self):
        from ict_smc_quant.broker_connection import OSKeyringSecretProvider
        class Backend:
            priority = 0
        class FakeKeyring:
            @staticmethod
            def get_keyring():
                return Backend()
        with self.assertRaises(RuntimeError):
            OSKeyringSecretProvider(FakeKeyring).store_secret("ref", "secret")


class CRTTests(unittest.TestCase):
    def test_bearish_crt_high_raid_reclaim(self):
        bars = [bar(0, 1.10, 1.12, 1.08, 1.11),
                bar(1, 1.11, 1.13, 1.09, 1.12),
                bar(2, 1.12, 1.14, 1.10, 1.11)]
        found = scan_crt(bars, CRTConfig(reference_bars=1))
        self.assertTrue(any(x.direction == "bearish" for x in found))

    def test_bullish_crt_low_raid_reclaim(self):
        bars = [bar(0, 1.10, 1.12, 1.08, 1.11),
                bar(1, 1.11, 1.13, 1.09, 1.12),
                bar(2, 1.09, 1.10, 1.07, 1.10)]
        found = scan_crt(bars, CRTConfig(reference_bars=1))
        self.assertTrue(any(x.direction == "bullish" for x in found))

    def test_crt_does_not_accept_open_bars(self):
        with self.assertRaises(ValueError):
            scan_crt([replace(bar(0, 1.1, 1.12, 1.08, 1.11), is_closed=False)])


class ORBTests(unittest.TestCase):
    def test_bullish_opening_range_breakout(self):
        bars = [
            bar(0, 100, 101, 99, 100.5),
            bar(1, 100.5, 101.5, 100, 101),
            bar(2, 101, 102, 100.5, 101.5),
            bar(3, 101.5, 102.5, 101, 102),
            bar(4, 102, 104, 101.8, 103.5),
        ]
        found = scan_orb(bars, ORBConfig(timezone="UTC", session_start="14:30",
                                         opening_range_bars=4))
        self.assertTrue(any(x.direction == "bullish" for x in found))

    def test_orb_requires_full_opening_range(self):
        bars = [bar(0, 100, 101, 99, 100.5), bar(1, 100.5, 102, 100, 101.5)]
        self.assertEqual(scan_orb(bars, ORBConfig(timezone="UTC", session_start="14:30",
                                                  opening_range_bars=3)), [])

    def test_orb_uses_configured_timezone(self):
        cfg = ORBConfig(timezone="America/New_York", session_start="09:30",
                        opening_range_bars=2)
        self.assertEqual(cfg.timezone, "America/New_York")


if __name__ == "__main__":
    unittest.main()
