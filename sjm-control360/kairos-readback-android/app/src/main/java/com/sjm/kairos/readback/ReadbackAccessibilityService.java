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
 * Only observes public SJM browser test text in Chrome. Never taps, types,
 * or saves unrelated page contents. With consent, sends classification and time.
 */
public class ReadbackAccessibilityService extends AccessibilityService {
    static final String PREFS = "sjm_readback_private";
    private static final String BUTTON = "COMPROBAR SERVIDOR VERCEL";
    private static final int MAX_NODES = 800;
    private static final int MAX_CHARS = 14000;
    private long lastStoredAt = 0L;
    private long lastDiagnosticAt = 0L;

    @Override protected void onServiceConnected() {
        super.onServiceConnected();
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
            .putBoolean("service_connected", true).apply();
    }

    @Override public void onAccessibilityEvent(AccessibilityEvent event) {
        if (event == null || event.getPackageName() == null ||
                !TextUtils.equals("com.android.chrome", event.getPackageName())) return;
        int type = event.getEventType();
        if (type != AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED &&
                type != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED &&
                type != AccessibilityEvent.TYPE_VIEW_SCROLLED) return;

        long now = System.currentTimeMillis();
        AccessibilityNodeInfo root = getRootInActiveWindow();
        String visible = root == null ? "" : normalize(collectVisibleText(root));

        boolean pageMarker = visible.contains(BUTTON)
            || visible.contains("SJM CONTROL 360")
            || visible.contains("PORTAL DE CONTINUIDAD Y PRUEBAS AUTORIZADAS");
        boolean success = visible.contains("VERCEL CONECTADO") &&
                          visible.contains("API RESPONDIO");
        boolean failed = visible.contains("VERCEL NO CONECTADO") ||
                         visible.contains("ERROR AL COMPROBAR");

        SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        long priorPageAt = prefs.getLong("last_page_marker_at_ms", 0L);
        boolean recentPage = priorPageAt > 0 && now >= priorPageAt
            && now - priorPageAt <= 120000L;
        // Tie the result to SJM page context within two minutes, but do not
        // require button/title/result to be simultaneously on screen.
        if (success && (pageMarker || recentPage)) {
            if (now - lastStoredAt >= 30000L) {
                lastStoredAt = now;
                prefs.edit().putString("state", "ANDROID_TEXT_OBSERVED")
                    .putString("observed_text", "VERCEL CONECTADO · API RESPONDIÓ")
                    .putLong("observed_at_ms", now)
                    .putString("source", "Chrome accessibility tree (local)")
                    .apply();
                ReadbackReporter.sendAsync(this, now, "ANDROID_TEXT_OBSERVED");
            }
        } else if (failed && (pageMarker || recentPage) && now - lastStoredAt >= 30000L) {
            lastStoredAt = now;
            prefs.edit().putString("state", "ANDROID_ERROR_TEXT_OBSERVED")
                .putString("observed_text", "ERROR O FALLA EN LA COMPROBACIÓN")
                .putLong("observed_at_ms", now)
                .putString("source", "Chrome accessibility tree (local)")
                .apply();
            ReadbackReporter.sendAsync(this, now, "ANDROID_ERROR_TEXT_OBSERVED");
        }

        if (now - lastDiagnosticAt >= 900L || pageMarker || success) {
            lastDiagnosticAt = now;
            SharedPreferences.Editor editor = prefs.edit()
                .putLong("last_chrome_event_at_ms", now)
                .putBoolean("last_chrome_tree_available", root != null)
                .putBoolean("last_page_marker_detected", pageMarker)
                .putBoolean("last_success_text_detected", success);
            if (pageMarker) editor.putLong("last_page_marker_at_ms", now);
            editor.apply();
        }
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
        if (text != null && text.length() > 0 && out.length() < MAX_CHARS)
            out.append(' ').append(text);
    }

    @Override public void onInterrupt() {}

    @Override public void onDestroy() {
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
            .putBoolean("service_connected", false).apply();
        super.onDestroy();
    }
}
