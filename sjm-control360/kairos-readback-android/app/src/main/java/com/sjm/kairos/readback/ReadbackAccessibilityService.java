package com.sjm.kairos.readback;

import android.accessibilityservice.AccessibilityService;
import android.content.SharedPreferences;
import android.text.TextUtils;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import java.text.Normalizer;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.Locale;

/**
 * Passive, local-only observer for the public SJM Vercel test in Chrome.
 * Never taps, types, sends network data or records unrelated applications.
 */
public class ReadbackAccessibilityService extends AccessibilityService {
    static final String PREFS = "sjm_readback_private";
    private static final String BUTTON = "COMPROBAR SERVIDOR VERCEL";
    private static final String TITLE = "SJM CONTROL 360";
    private static final int MAX_NODES = 700;
    private static final int MAX_CHARS = 12000;
    private long lastStoredAt = 0L;

    @Override protected void onServiceConnected() {
        super.onServiceConnected();
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
            .putBoolean("service_connected", true).apply();
    }

    @Override public void onAccessibilityEvent(AccessibilityEvent event) {
        if (event == null || event.getPackageName() == null
            || !TextUtils.equals("com.android.chrome", event.getPackageName())) return;
        int type = event.getEventType();
        if (type != AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED
            && type != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) return;

        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return;
        String visibleText = normalize(collectVisibleText(root));
        boolean correctPage = visibleText.contains(TITLE) && visibleText.contains(BUTTON);
        boolean successText = visibleText.contains("VERCEL CONECTADO")
            && visibleText.contains("API RESPONDIO");
        if (!correctPage || !successText) return;

        long now = System.currentTimeMillis();
        if (now - lastStoredAt < 2500L) return;
        lastStoredAt = now;
        // This records words observed in Chrome's accessibility tree, NOT proof
        // that a particular remote KAIRÓS command physically pressed a button.
        SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        prefs.edit()
            .putString("state", "ANDROID_TEXT_OBSERVED")
            .putString("observed_text", "VERCEL CONECTADO · API RESPONDIÓ")
            .putLong("observed_at_ms", now)
            .putString("source", "Chrome accessibility tree (local)")
            .apply();
    }

    static String normalize(String input) {
        return Normalizer.normalize(input, Normalizer.Form.NFD)
            .replaceAll("\\p{M}+", "")
            .toUpperCase(Locale.ROOT).replaceAll("\\s+", " ");
    }

    private static String collectVisibleText(AccessibilityNodeInfo root) {
        StringBuilder result = new StringBuilder();
        Deque<AccessibilityNodeInfo> nodes = new ArrayDeque<>();
        nodes.push(root);
        int inspected = 0;
        while (!nodes.isEmpty() && inspected++ < MAX_NODES && result.length() < MAX_CHARS) {
            AccessibilityNodeInfo node = nodes.pop();
            if (!node.isVisibleToUser()) continue;
            append(result, node.getText());
            append(result, node.getContentDescription());
            for (int i = node.getChildCount() - 1; i >= 0; i--) {
                AccessibilityNodeInfo child = node.getChild(i);
                if (child != null) nodes.push(child);
            }
        }
        return result.toString();
    }

    private static void append(StringBuilder out, CharSequence text) {
        if (text != null && text.length() > 0 && out.length() < MAX_CHARS) {
            out.append(' ').append(text);
        }
    }

    @Override public void onInterrupt() { }

    @Override public void onDestroy() {
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
            .putBoolean("service_connected", false).apply();
        super.onDestroy();
    }
}
