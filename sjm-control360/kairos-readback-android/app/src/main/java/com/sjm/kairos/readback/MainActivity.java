package com.sjm.kairos.readback;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Bundle;
import android.provider.Settings;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.accessibility.AccessibilityManager;
import android.widget.Button;
import android.widget.EditText;
import android.text.InputType;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.text.DateFormat;
import java.util.Date;

public class MainActivity extends Activity {
    private TextView result;
    private EditText pairingCode;
    private Button saveCode;
    private Button consentButton;
    private final SharedPreferences.OnSharedPreferenceChangeListener listener =
        (prefs, key) -> { if ("remote_state".equals(key) || "last_upload_ack_ms".equals(key) || "remote_click_state".equals(key) || "last_fresh_click_verified_at_ms".equals(key)) refreshState(false); };

    private void sendPending() {
        SharedPreferences prefs = getSharedPreferences(ReadbackAccessibilityService.PREFS, MODE_PRIVATE);
        ReadbackReporter.sendAsync(this, prefs.getLong("observed_at_ms", 0L), prefs.getString("state", ""));
        ReadbackReporter.sendClickSequenceAsync(this,
            prefs.getLong("last_target_click_at_ms",0L),
            prefs.getLong("last_fresh_click_verified_at_ms",0L));
    }

    private int checkCount = 0;

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(Color.rgb(245,249,253));
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(28,48,28,40);
        scroll.addView(content);
        TextView title = label("KAIRÓS 360 · LECTOR DE CLIC V4",29,Color.rgb(9,47,83));
        title.setTypeface(null,1);
        content.addView(title);
        content.addView(label("DIAGNÓSTICO DE LECTURA EN CHROME",18,Color.rgb(35,93,138)));
        content.addView(spacer(22));
        result = label("Comprobando…",20,Color.rgb(15,46,71));
        result.setPadding(20,22,20,22);
        result.setBackgroundColor(Color.WHITE);
        content.addView(result);
        content.addView(spacer(22));
        Button enable = button("1. ACTIVAR LECTOR DE ACCESIBILIDAD");
        enable.setOnClickListener(v -> startActivity(
            new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)));
        content.addView(enable);
        content.addView(spacer(12));
        Button refresh = button("2. ACTUALIZAR RESULTADO");
        refresh.setOnClickListener(v -> refreshState(true));
        content.addView(refresh);
        content.addView(spacer(12));
        Button reset = button("BORRAR PRUEBA ANTERIOR");
        reset.setOnClickListener(v -> {
            getSharedPreferences(ReadbackAccessibilityService.PREFS,MODE_PRIVATE)
                .edit().remove("state").remove("observed_text")
                .remove("observed_at_ms").remove("source")
                .remove("last_chrome_event_at_ms")
                .remove("last_page_marker_at_ms")
                .remove("last_chrome_tree_available")
                .remove("last_page_marker_detected")
                .remove("last_success_text_detected").apply();
            refreshState(true);
        });

        content.addView(reset);
        content.addView(spacer(18));
        content.addView(label("VINCULACIÓN PRIVADA CON CONTROL 360",18,Color.rgb(9,47,83)));
        pairingCode = new EditText(this);
        pairingCode.setSingleLine(true);
        pairingCode.setTextSize(19);
        pairingCode.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        pairingCode.setHint("Pegar código de vinculación una sola vez");
        content.addView(pairingCode);
        Button save = button("3. GUARDAR CÓDIGO SEGURO");
        save.setOnClickListener(v -> {
            try {
                SecureDeviceToken.save(this,pairingCode.getText().toString().trim());
                pairingCode.setText("");
                sendPending();
                Toast.makeText(this,"Código guardado en AndroidKeyStore",Toast.LENGTH_SHORT).show();
            } catch(Exception ex) {
                Toast.makeText(this,"Código incorrecto; debe contener 64 caracteres",Toast.LENGTH_LONG).show();
            }
            refreshState(true);
        });
        saveCode = save;
        content.addView(save);
        Button consent=button("4. AUTORIZAR / PAUSAR ENVÍO AUTOMÁTICO");
        consent.setOnClickListener(v -> {
            SharedPreferences p=getSharedPreferences(ReadbackAccessibilityService.PREFS,MODE_PRIVATE);
            boolean next=!p.getBoolean("remote_reporting_consent",false);
            p.edit().putBoolean("remote_reporting_consent",next).apply();
            if (next) sendPending();
            refreshState(true);
        });
        consentButton = consent;
        content.addView(consent);
        Button send = button("5. ENVIAR ÚLTIMO RESULTADO A CONTROL 360");
        send.setOnClickListener(v -> {
            SharedPreferences p=getSharedPreferences(ReadbackAccessibilityService.PREFS,MODE_PRIVATE);
            String state=p.getString("state","");
            long observed=p.getLong("observed_at_ms",0L);
            if(!p.getBoolean("remote_reporting_consent",false))
                Toast.makeText(this,"Primero autorice el envío",Toast.LENGTH_LONG).show();
            else if(SecureDeviceToken.load(this)==null)
                Toast.makeText(this,"Primero guarde su código seguro",Toast.LENGTH_LONG).show();
            else if(observed<=0 || state.isEmpty())
                Toast.makeText(this,"Todavía no hay lectura de Chrome",Toast.LENGTH_LONG).show();
            else ReadbackReporter.sendAsync(this,observed,state);
            refreshState(true);
        });
        content.addView(send);
        content.addView(spacer(20));
        content.addView(label("Esta herramienta solo lee el resultado de la prueba SJM " +
            "en Chrome; con tu autorización manda solo un resultado y su hora a CONTROL 360. " +
            "No envía la pantalla completa ni controla Chrome. La lectura no demuestra quién pulsó el botón.",
            17,Color.rgb(58,89,117)));
        setContentView(scroll);
        refreshState(false);
    }

    @Override protected void onResume() {
        super.onResume();
        getSharedPreferences(ReadbackAccessibilityService.PREFS, MODE_PRIVATE).registerOnSharedPreferenceChangeListener(listener);
        if (result != null) refreshState(false);
    }

    @Override protected void onPause() {
        getSharedPreferences(ReadbackAccessibilityService.PREFS, MODE_PRIVATE).unregisterOnSharedPreferenceChangeListener(listener);
        super.onPause();
    }

    private boolean accessibilityServiceEnabled() {
        AccessibilityManager manager =
            (AccessibilityManager)getSystemService(ACCESSIBILITY_SERVICE);
        if (manager == null) return false;
        for (AccessibilityServiceInfo info :
                manager.getEnabledAccessibilityServiceList(
                    AccessibilityServiceInfo.FEEDBACK_ALL_MASK)) {
            if (info.getResolveInfo() == null ||
                    info.getResolveInfo().serviceInfo == null) continue;
            String servicePackage = info.getResolveInfo().serviceInfo.packageName;
            String serviceName = info.getResolveInfo().serviceInfo.name;
            if (getPackageName().equals(servicePackage) &&
                    ReadbackAccessibilityService.class.getName().equals(serviceName)) {
                return true;
            }
        }
        return false;
    }

    private void refreshState(boolean tapped) {
        SharedPreferences p = getSharedPreferences(ReadbackAccessibilityService.PREFS,MODE_PRIVATE);
        boolean enabled = accessibilityServiceEnabled();
        long chromeSeen = p.getLong("last_chrome_event_at_ms", 0L);
        boolean rootReady = p.getBoolean("last_chrome_tree_available",false);
        long pageAt = p.getLong("last_page_marker_at_ms",0L);
        String state = p.getString("state","");
        long observedAt = p.getLong("observed_at_ms",0L);

        StringBuilder info = new StringBuilder();
        info.append("ACCESIBILIDAD: ")
            .append(enabled ? "ACTIVA" : "DESACTIVADA");
        info.append("\n\nCHROME: ");
        if (chromeSeen == 0) info.append("SIN EVENTOS DETECTADOS");
        else if (!rootReady) info.append("EVENTO RECIBIDO, PERO SIN LECTURA DE PANTALLA");
        else info.append("EVENTOS RECIBIDOS");
        if (chromeSeen > 0)
            info.append("\nÚltimo evento: ").append(formatDate(chromeSeen));

        info.append("\n\nPÁGINA SJM: ");
        info.append(pageAt > 0 ? "DETECTADA" : "NO DETECTADA");

        info.append("\n\nRESULTADO: ");
        if (TextUtils.equals(state,"ANDROID_TEXT_OBSERVED") && observedAt>0) {
            info.append("TEXTO OBSERVADO EN CHROME");
            info.append("\n").append(p.getString("observed_text",""));
            info.append("\nHora: ").append(formatDate(observedAt));
            info.append("\nLectura local confirmada. Clic físico no verificado.");
        } else if (TextUtils.equals(state,"ANDROID_ERROR_TEXT_OBSERVED") && observedAt>0) {
            info.append("ERROR VISIBLE EN CHROME");
            info.append("\nHora: ").append(formatDate(observedAt));
        } else if (!enabled) {
            info.append("PENDIENTE");
            info.append("\nActive el servicio de esta versión V4 en Accesibilidad.");
        } else if (chromeSeen == 0) {
            info.append("PENDIENTE");
            info.append("\nAbra Chrome y visite la página de prueba SJM.");
        } else if (!rootReady) {
            info.append("PENDIENTE");
            info.append("\nChrome no permitió leer el árbol accesible.");
        } else if (pageAt == 0) {
            info.append("PENDIENTE");
            info.append("\nNo se reconoció la página SJM. Revise que Chrome " +
                "muestre el botón COMPROBAR SERVIDOR VERCEL.");
        } else {
            info.append("PENDIENTE");
            info.append("\nLa página fue detectada, pero falta el mensaje " +
                "VERCEL CONECTADO · API RESPONDIÓ.");
        }

        boolean paired=SecureDeviceToken.load(this)!=null;
        boolean consent=p.getBoolean("remote_reporting_consent",false);
        boolean rejected = "REPORTE_RECHAZADO_401".equals(p.getString("remote_state","")) || "REPORTE_RECHAZADO_403".equals(p.getString("remote_state",""));
        pairingCode.setVisibility(!paired || rejected ? View.VISIBLE : View.GONE);
        saveCode.setVisibility(pairingCode.getVisibility());
        consentButton.setText(consent ? "Pausar envío automático" : "Autorizar envío automático");
        info.append("\n\nSERVIDOR: ").append(paired ? "CÓDIGO GUARDADO" : "SIN VINCULAR");
        info.append("\nENVÍO AUTOMÁTICO: ").append(consent ? "AUTORIZADO" : "DESACTIVADO");
        info.append("\nÚLTIMO ENVÍO: ").append(p.getString("remote_state","SIN REPORTES"));
        long lastClick=p.getLong("last_target_click_at_ms",0L);
        long freshResponse=p.getLong("last_fresh_click_verified_at_ms",0L);
        info.append("\n\nBOTÓN DE PRUEBA: ").append(lastClick>0 ? "EVENTO CLIC OBSERVADO" : "SIN CLIC DETECTADO");
        if(lastClick>0)info.append("\nHora clic: ").append(formatDate(lastClick));
        info.append("\nRESPUESTA TRAS CLIC: ").append(freshResponse>=lastClick && lastClick>0 ?
              "CONFIRMADA" : "PENDIENTE");
        info.append("\nACUSE CLIC+RESPUESTA: ").append(p.getString("remote_click_state","SIN REPORTES"));
        info.append("\nAutor del clic: NO IDENTIFICABLE SOLO POR ACCESIBILIDAD");
        if (tapped) {
            ++checkCount;
            info.append("\n\nACTUALIZACIÓN #").append(checkCount)
                .append(" · ").append(
                    DateFormat.getTimeInstance(DateFormat.MEDIUM).format(new Date()));
        }
        result.setText(info.toString());
        if (tapped) Toast.makeText(this,
            "Comprobación actualizada #" + checkCount,
            Toast.LENGTH_SHORT).show();
    }

    private static String formatDate(long timestamp) {
        return DateFormat.getDateTimeInstance().format(new Date(timestamp));
    }
    private TextView label(String text,int size,int color) {
        TextView tv = new TextView(this);
        tv.setText(text);
        tv.setTextSize(size);
        tv.setTextColor(color);
        tv.setGravity(Gravity.START);
        return tv;
    }
    private Button button(String caption) {
        Button b = new Button(this);
        b.setText(caption);
        b.setTextSize(18);
        b.setAllCaps(false);
        b.setMinHeight(62);
        return b;
    }
    private View spacer(int dp) {
        View v = new View(this);
        v.setLayoutParams(new LinearLayout.LayoutParams(
            1,(int)(dp*getResources().getDisplayMetrics().density)));
        return v;
    }
}
