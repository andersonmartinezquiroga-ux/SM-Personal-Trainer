package com.sjm.kairos.readback;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Bundle;
import android.provider.Settings;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.text.DateFormat;
import java.util.Date;

public class MainActivity extends Activity {
    private TextView result;
    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(Color.rgb(245,249,253));
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(28,48,28,40);
        scroll.addView(content);
        TextView title = label("KAIRÓS 360",29,Color.rgb(9,47,83));
        title.setTypeface(null,1);
        content.addView(title);
        content.addView(label("LECTOR DE RESPUESTA · PRUEBA ANDROID",
            18,Color.rgb(35,93,138)));
        content.addView(spacer(26));
        result = label("Sin observación",21,Color.rgb(15,46,71));
        result.setPadding(20,22,20,22);
        result.setBackgroundColor(Color.WHITE);
        content.addView(result);
        content.addView(spacer(24));
        Button enable = button("1. ACTIVAR LECTOR DE ACCESIBILIDAD");
        enable.setOnClickListener(v -> startActivity(
            new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)));
        content.addView(enable);
        content.addView(spacer(12));
        Button refresh = button("2. ACTUALIZAR RESULTADO");
        refresh.setOnClickListener(v -> refreshState());
        content.addView(refresh);
        content.addView(spacer(12));
        Button reset = button("BORRAR PRUEBA ANTERIOR");
        reset.setOnClickListener(v -> {
            getSharedPreferences(ReadbackAccessibilityService.PREFS,MODE_PRIVATE)
                .edit().remove("state").remove("observed_text")
                .remove("observed_at_ms").remove("source").apply();
            refreshState();
        });
        content.addView(reset);
        content.addView(spacer(22));
        content.addView(label("El lector observa únicamente el texto de la prueba SJM " +
            "en Google Chrome. No toca botones, no accede a otras aplicaciones " +
            "y no se comunica por Internet. La lectura local no demuestra " +
            "quién pulsó el botón.",17,Color.rgb(58,89,117)));
        setContentView(scroll);
        refreshState();
    }

    @Override protected void onResume() {
        super.onResume();
        if (result != null) refreshState();
    }

    private void refreshState() {
        SharedPreferences p = getSharedPreferences(ReadbackAccessibilityService.PREFS,MODE_PRIVATE);
        boolean enabled = p.getBoolean("service_connected",false);
        String state = p.getString("state","");
        long when = p.getLong("observed_at_ms",0L);
        StringBuilder text = new StringBuilder();
        text.append("Servicio: ").append(enabled ? "Conectado":"No activado o detenido");
        text.append("\n\nLectura: ");
        if (TextUtils.equals(state,"ANDROID_TEXT_OBSERVED") && when>0) {
            text.append("TEXTO OBSERVADO EN CHROME");
            text.append("\n").append(p.getString("observed_text",""));
            text.append("\nFecha: ").append(
                DateFormat.getDateTimeInstance().format(new Date(when)));
            text.append("\n\nVerificación local: sí");
            text.append("\nVerificación independiente del clic: pendiente");
        } else {
            text.append("PENDIENTE");
            text.append("\nAbra la web de respaldo en Chrome y pulse " +
                "COMPROBAR SERVIDOR VERCEL.");
        }
        result.setText(text.toString());
    }

    private TextView label(String text,int size,int color) {
        TextView tv=new TextView(this);
        tv.setText(text);tv.setTextSize(size);tv.setTextColor(color);
        tv.setGravity(Gravity.START);
        return tv;
    }
    private Button button(String caption) {
        Button b=new Button(this);
        b.setText(caption);b.setTextSize(18);
        b.setAllCaps(false);b.setMinHeight(62);
        return b;
    }
    private View spacer(int dp) {
        View v=new View(this);
        v.setLayoutParams(new LinearLayout.LayoutParams(1,
            (int)(dp*getResources().getDisplayMetrics().density)));
        return v;
    }
}
