"""Android source contracts. APK and phone checks run outside CI."""

import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
import zipfile

from apps.android_client.build import ANDROID, HERE, NATIVE, executable_manifest, verify
from apps.android_client.build_uni import PLUGIN


class AndroidClientTests(unittest.TestCase):
    def test_library_manifest_is_private(self):
        root = ET.parse(NATIVE / "AndroidManifest.xml").getroot()
        self.assertEqual(root.find("application/activity").get(ANDROID + "exported"), "false")
        self.assertIsNone(root.find("application/receiver"))
        service = root.find("application/service")
        for key, value in dict(exported="false", stopWithTask="true",
                               process=":lac_worker", foregroundServiceType="specialUse").items():
            self.assertEqual(service.get(ANDROID + key), value)
        self.assertEqual(service.find("property").get(ANDROID + "name"),
                         "android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE")

    def test_apk_exports_only_launcher(self):
        root = ET.fromstring(executable_manifest())
        self.assertEqual(root.get("package"), "org.localaicluster.worker.standby")
        application = root.find("application")
        self.assertEqual(application.get(ANDROID + "allowBackup"), "false")
        self.assertEqual([node.tag for node in application if node.get(ANDROID + "exported") == "true"],
                         ["activity"])
        self.assertEqual(application.find("activity/intent-filter/category").get(ANDROID + "name"),
                         "android.intent.category.LAUNCHER")
        self.assertEqual({p.get(ANDROID + "name") for p in root.findall("uses-permission")}, {
            "android.permission." + key for key in ("INTERNET", "FOREGROUND_SERVICE",
                                                     "FOREGROUND_SERVICE_SPECIAL_USE", "POST_NOTIFICATIONS")})

    def test_one_touch_defaults(self):
        ui = (NATIVE / "NodeActivity.kt").read_text("utf8")
        service = (NATIVE / "NodeService.kt").read_text("utf8")
        self.assertNotIn("CheckBox", ui)
        self.assertNotIn("SeekBar", ui)
        self.assertIn("pending = intent.getStringExtra", ui)
        self.assertIn("pairing.getString(DESKTOP, null) == null", ui)
        self.assertNotIn("90000L", service)
        self.assertIn("!powered(this@NodeService)", service)
        self.assertIn("pssMiB >= limit", service)
        self.assertEqual(ET.fromstring(executable_manifest()).get(ANDROID + "versionCode"), "6")

    def test_uts_target_matches_library(self):
        uni = HERE / "uni"
        config = json.loads((uni / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(config["vueVersion"], "3")
        bridge = (uni / PLUGIN / "index.uts").read_text(encoding="utf-8")
        manifest = ET.parse(NATIVE / "AndroidManifest.xml").getroot()
        target = manifest.find("application/activity").get(ANDROID + "name")
        self.assertIn(target, bridge)
        self.assertIn("openWorker", bridge)
        self.assertNotIn("startForegroundService", bridge)

    def test_signing_material_is_rejected(self):
        with tempfile.TemporaryDirectory() as scratch:
            artifact = Path(scratch) / "bad.apk"
            with zipfile.ZipFile(artifact, "w") as apk:
                apk.writestr("temp.p12", "")
            with self.assertRaisesRegex(RuntimeError, "Invalid package"):
                verify(artifact)
