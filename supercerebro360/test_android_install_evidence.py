import unittest
from unittest.mock import patch
import android_pwa_check as check


class InstallEvidence(unittest.TestCase):
    def observe(self, message):
        with patch.dict(check.REPORT, pwa_installation="not_tested", blocker=None, webapk_package_found=False), \
             patch.object(check, "dump_ui", side_effect=['<node clickable="true" text="Instalar SJM 360"/>', '<node clickable="true" text="Install"/>', '<node clickable="true" text="' + message + '"/>']), \
             patch.object(check, "tap"), patch.object(check, "adb", return_value="package:org.chromium.webapk.other"), \
             patch.object(check.time, "time", side_effect=[0, 1, 2, 3, 100]), patch.object(check.time, "sleep"):
            check.install_pwa()
            return check.REPORT.copy()

    def test_unrelated_webapk(self):
        self.assertEqual(self.observe("")["pwa_installation"], "install_prompt_opened_but_completion_unverified")

    def test_generic_notification(self):
        self.assertIsNotNone(self.observe("App installed")["blocker"])

    def test_target_event(self):
        self.assertEqual(self.observe("SJM 360 quedó instalada por decisión tuya.")["pwa_installation"], "installed_event_observed")
