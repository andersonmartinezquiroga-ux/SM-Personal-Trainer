#!/usr/bin/env python3
"""Isolated Android emulator PWA install check. Never requests mic/audio or touches a physical phone."""
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
ARTIFACTS = pathlib.Path("artifacts")
ARTIFACTS.mkdir(exist_ok=True)
REPORT = {
    "check": "sc360_work056_android_pwa_install",
    "device_class": "android_emulator",
    "api_level": None,
    "browser": None,
    "page_opened": False,
    "pwa_install_event": "not_tested",
    "pwa_installation": "not_tested",
    "webapk_package_found": False,
    "microphone": "not_requested",
    "speaker_audio": "not_requested",
    "physical_motorola": "not_accessed",
    "native_apk": "not_built",
    "blocker": None,
}

def run(args, timeout=30, check=True):
    result = subprocess.run(args, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=timeout)
    if check and result.returncode:
        raise RuntimeError(f"{' '.join(args)} exited {result.returncode}: {result.stdout[-1800:]}")
    return result.stdout.strip()

def adb(*args, timeout=30, check=True):
    return run(["adb", *args], timeout=timeout, check=check)

def wait_for_boot():
    adb("wait-for-device", timeout=120)
    for _ in range(180):
        if adb("shell", "getprop", "sys.boot_completed", timeout=10, check=False).strip() == "1":
            return
        time.sleep(2)
    raise RuntimeError("Android emulator did not finish booting.")

def dump_ui(name):
    adb("shell", "uiautomator", "dump", "/sdcard/sc360-window.xml", timeout=35, check=False)
    xml = adb("shell", "cat", "/sdcard/sc360-window.xml", timeout=15, check=False)
    if xml.startswith("<?xml") or "<hierarchy" in xml:
        (ARTIFACTS / name).write_text(xml, encoding="utf-8")
        return xml
    return ""

def nodes(xml):
    try:
        return list(ET.fromstring(xml).iter("node"))
    except Exception:
        return []

def tap(node):
    bounds = node.attrib.get("bounds", "")
    match = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", bounds)
    if not match:
        return False
    x1, y1, x2, y2 = map(int, match.groups())
    adb("shell", "input", "tap", str((x1+x2)//2), str((y1+y2)//2))
    time.sleep(2)
    return True

def find_text(xml, patterns, clickable=True):
    for node in nodes(xml):
        value = (node.attrib.get("text", "") + " " + node.attrib.get("content-desc", "")).strip()
        if clickable and node.attrib.get("clickable") != "true":
            continue
        if any(re.search(pattern, value, re.I) for pattern in patterns):
            return node
    return None

def tap_text(xml, patterns):
    node = find_text(xml, patterns)
    return tap(node) if node is not None else False

def open_chrome():
    package = adb("shell", "pm", "path", "com.android.chrome", check=False)
    if "package:" not in package:
        REPORT["blocker"] = "Chrome is not installed in the selected Play Store emulator image."
        return False
    REPORT["browser"] = "com.android.chrome"
    adb("shell", "am", "force-stop", "com.android.chrome", check=False)
    adb("shell", "am", "start", "-a", "android.intent.action.VIEW",
        "-d", "http://localhost:8091/supercerebro360/chat.html",
        "-p", "com.android.chrome", timeout=30, check=False)
    time.sleep(8)
    for attempt in range(24):
        xml = dump_ui(f"android-ui-{attempt:02d}.xml")
        if not xml:
            time.sleep(2)
            continue
        if re.search(r"Instalar SJM 360|Install app|Add to Home screen", xml, re.I):
            REPORT["page_opened"] = True
            return True
        if find_text(xml, [r"accept\s*&\s*continue", r"aceptar y continuar", r"no thanks", r"no gracias", r"use without an account", r"usar sin cuenta"]):
            node = find_text(xml, [r"accept\s*&\s*continue", r"aceptar y continuar", r"no thanks", r"no gracias", r"use without an account", r"usar sin cuenta"])
            tap(node)
            continue
        if find_text(xml, [r"menu_button", r"menu"] , clickable=False):
            REPORT["page_opened"] = True
            return True
        time.sleep(2)
    REPORT["blocker"] = "Chrome opened but the page or install controls were not exposed in the Android accessibility tree."
    return False

def install_pwa():
    xml = dump_ui("android-ui-before-install.xml")
    # This button is only made visible after Chrome emits beforeinstallprompt.
    button = find_text(xml, [r"Instalar SJM 360"])
    if button is not None:
        REPORT["pwa_install_event"] = "beforeinstallprompt_received"
        tap(button)
    else:
        # Fallback to Chrome's own app menu; never infer installability from a manifest alone.
        menu = next((n for n in nodes(xml)
                     if "menu_button" in n.attrib.get("resource-id", "")), None)
        if menu is not None:
            tap(menu)
            xml = dump_ui("android-ui-menu.xml")
            item = find_text(xml, [r"Install app", r"Add to Home screen", r"Instalar aplicación", r"Añadir a pantalla de inicio"])
            if item is not None:
                REPORT["pwa_install_event"] = "chrome_menu_install_option"
                tap(item)
            else:
                REPORT["pwa_installation"] = "blocked_install_option_not_offered"
                REPORT["blocker"] = "Android Chrome did not expose an install option for the PWA."
                return
        else:
            REPORT["pwa_installation"] = "blocked_install_control_not_exposed"
            REPORT["blocker"] = "The PWA install button and Chrome menu button were not exposed."
            return

    # Confirm only the PWA install dialog inside this disposable emulator.
    deadline = time.time() + 35
    while time.time() < deadline:
        xml = dump_ui("android-ui-install-dialog.xml")
        confirm = find_text(xml, [r"^Install$", r"^Add$", r"^Instalar$", r"^Añadir$"])
        if confirm is not None:
            tap(confirm)
            break
        if re.search(r"Install app|Add to Home screen|Instalar aplicación|Añadir a pantalla de inicio", xml, re.I):
            # Some Chrome builds render the primary action as a node with a content description.
            confirm = find_text(xml, [r"Install", r"Add", r"Instalar", r"Añadir"])
            if confirm is not None:
                tap(confirm)
                break
        time.sleep(2)

    deadline = time.time() + 45
    while time.time() < deadline:
        xml = dump_ui("android-ui-after-install.xml")
        if re.search(r"SJM 360 quedó instalada|App installed|Added to Home screen|Añadida a la pantalla de inicio", xml, re.I):
            REPORT["pwa_installation"] = "installed_event_observed"
            break
        packages = adb("shell", "pm", "list", "packages", check=False)
        if re.search(r"org\.chromium\.webapk", packages):
            REPORT["webapk_package_found"] = True
            REPORT["pwa_installation"] = "webapk_package_installed"
            break
        time.sleep(3)
    if REPORT["pwa_installation"] == "not_tested":
        REPORT["pwa_installation"] = "install_prompt_opened_but_completion_unverified"
        REPORT["blocker"] = "Chrome exposed the install action, but no appinstalled event or WebAPK package was observed."

def main():
    server = None
    exit_code = 0
    try:
        wait_for_boot()
        REPORT["api_level"] = adb("shell", "getprop", "ro.build.version.sdk")
        # ADB reverse keeps the origin localhost on Android, which is a secure context for PWA testing.
        server = subprocess.Popen([sys.executable, "-m", "http.server", "8091",
                                   "--bind", "127.0.0.1", "--directory", str(ROOT)],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(30):
            try:
                urllib.request.urlopen("http://127.0.0.1:8091/supercerebro360/chat.html", timeout=2).read(64)
                break
            except Exception:
                time.sleep(1)
        else:
            raise RuntimeError("Local test server did not start.")
        adb("reverse", "tcp:8091", "tcp:8091")
        if open_chrome():
            xml = dump_ui("android-ui-page-before-install.xml")
            if re.search(r"Allow microphone|Allow access to microphone|Permitir micrófono", xml, re.I):
                raise RuntimeError("Unexpected microphone permission dialog appeared on page load.")
            # No microphone or speaker control is tapped anywhere in this script.
            install_pwa()
        else:
            REPORT["pwa_installation"] = "blocked_chrome_or_page_unavailable"
        try:
            screenshot = subprocess.run(["adb", "exec-out", "screencap", "-p"],
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15)
            if screenshot.returncode == 0 and screenshot.stdout:
                (ARTIFACTS / "android-emulator-pwa.png").write_bytes(screenshot.stdout)
        except Exception:
            pass
    except Exception as exc:
        REPORT["blocker"] = str(exc)[:1200]
        REPORT["pwa_installation"] = "blocked_emulator_check_error"
        exit_code = 2
    finally:
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
        (ARTIFACTS / "android-emulator-report.json").write_text(
            json.dumps(REPORT, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(REPORT, ensure_ascii=False, indent=2))
        print("MICROPHONE=NOT_REQUESTED SPEAKER_AUDIO=NOT_REQUESTED PHYSICAL_MOTOROLA=NOT_ACCESSED")
    if exit_code:
        raise SystemExit(exit_code)

if __name__ == "__main__":
    main()
