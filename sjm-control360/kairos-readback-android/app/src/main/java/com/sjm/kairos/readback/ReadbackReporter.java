package com.sjm.kairos.readback;

import android.content.Context;
import android.content.SharedPreferences;
import org.json.JSONObject;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Client-reported browser evidence only; never physical-button proof. */
final class ReadbackReporter {
  private static final String ENDPOINT =
    "https://dfqjwlsgqetyxdrsuviy.supabase.co/functions/v1/kairos-readback-v1";
  private static final ExecutorService WORK=Executors.newSingleThreadExecutor();
  private ReadbackReporter(){}

  static void sendAsync(Context context,long observedAt,String status) {
    Context app=context.getApplicationContext();
    if(observedAt<=0||!(
       "ANDROID_TEXT_OBSERVED".equals(status)||
       "ANDROID_ERROR_TEXT_OBSERVED".equals(status)))return;
    SharedPreferences p=app.getSharedPreferences(ReadbackAccessibilityService.PREFS,Context.MODE_PRIVATE);
    if(!p.getBoolean("remote_reporting_consent",false))return;
    if(p.getLong("last_upload_ack_ms",0L)==observedAt)return;
    String token=SecureDeviceToken.load(app);
    if(token==null){
      p.edit().putString("remote_state","SIN_VINCULAR").apply();
      return;
    }
    p.edit().putString("remote_state","ENVIANDO").apply();
    WORK.execute(()->send(app,token,observedAt,status));
  }

  private static void send(Context app,String token,long observedAt,String status) {
    HttpURLConnection conn=null;
    SharedPreferences p=app.getSharedPreferences(ReadbackAccessibilityService.PREFS,Context.MODE_PRIVATE);
    if(!p.getBoolean("remote_reporting_consent",false) || p.getLong("last_upload_ack_ms",0L)==observedAt)return;
    try{
      SimpleDateFormat df=new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSS'Z'",Locale.ROOT);
      df.setTimeZone(TimeZone.getTimeZone("UTC"));
      JSONObject payload=new JSONObject();
      payload.put("status",status);
      payload.put("observedAt",df.format(new Date(observedAt)));
      byte[] body=payload.toString().getBytes(StandardCharsets.UTF_8);
      conn=(HttpURLConnection)new URL(ENDPOINT).openConnection();
      conn.setRequestMethod("POST");
      conn.setConnectTimeout(8000);
      conn.setReadTimeout(8000);
      conn.setUseCaches(false);
      conn.setDoOutput(true);
      conn.setRequestProperty("Authorization","Bearer "+token);
      conn.setRequestProperty("Content-Type","application/json");
      conn.setFixedLengthStreamingMode(body.length);
      try(OutputStream out=conn.getOutputStream()){out.write(body);}
      int statusCode=conn.getResponseCode();
      boolean accepted=false;
      if(statusCode==200){
        try(InputStream in=conn.getInputStream()){
          java.io.ByteArrayOutputStream response=new java.io.ByteArrayOutputStream();
          byte[] buf=new byte[1024];
          int n;
          while((n=in.read(buf))!=-1){
            if(response.size()+n>8192)throw new org.json.JSONException("Oversized response");
            response.write(buf,0,n);
          }
          accepted=new JSONObject(response.toString("UTF-8")).optBoolean("accepted",false);
        }
      }
      if(accepted)p.edit()
          .putLong("last_upload_ack_ms",observedAt)
          .putString("remote_state","REPORTE_ACEPTADO_SIN_PRUEBA_FISICA").apply();
      else p.edit().putString("remote_state","REPORTE_RECHAZADO_"+statusCode).apply();
    }catch(Exception error){
      p.edit().putString("remote_state","ERROR: "+error.getClass().getSimpleName()).apply();
    }finally{if(conn!=null)conn.disconnect();}
  }

  /** Reports a Chrome AccessibilityService click event followed by a fresh
   *  pending->success transition. Cannot identify which actor initiated click. */
  static void sendClickSequenceAsync(Context context,long clickAt,long observedAt) {
    Context app=context.getApplicationContext();
    if(clickAt<=0L||observedAt<clickAt||observedAt-clickAt>20000L)return;
    SharedPreferences p=app.getSharedPreferences(ReadbackAccessibilityService.PREFS,Context.MODE_PRIVATE);
    if(!p.getBoolean("remote_reporting_consent",false))return;
    if(p.getLong("last_click_upload_ack_ms",0L)==clickAt)return;
    String token=SecureDeviceToken.load(app);
    if(token==null){
      p.edit().putString("remote_click_state","SIN_VINCULAR").apply();
      return;
    }
    p.edit().putString("remote_click_state","ENVIANDO_EVENTO_CLIC").apply();
    WORK.execute(()->sendClickSequence(app,token,clickAt,observedAt));
  }

  private static void sendClickSequence(Context app,String token,long clickAt,long observedAt) {
    SharedPreferences p=app.getSharedPreferences(ReadbackAccessibilityService.PREFS,Context.MODE_PRIVATE);
    if(!p.getBoolean("remote_reporting_consent",false) ||
       p.getLong("last_click_upload_ack_ms",0L)==clickAt)return;
    HttpURLConnection conn=null;
    try{
      SimpleDateFormat format=new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSS'Z'",Locale.ROOT);
      format.setTimeZone(TimeZone.getTimeZone("UTC"));
      JSONObject payload=new JSONObject();
      payload.put("clickAt",format.format(new Date(clickAt)));
      payload.put("observedAt",format.format(new Date(observedAt)));
      byte[] body=payload.toString().getBytes(StandardCharsets.UTF_8);
      conn=(HttpURLConnection)new URL(
          "https://dfqjwlsgqetyxdrsuviy.supabase.co/functions/v1/kairos-click-proof-v1"
          ).openConnection();
      conn.setRequestMethod("POST");
      conn.setConnectTimeout(8000);
      conn.setReadTimeout(8000);
      conn.setUseCaches(false);
      conn.setDoOutput(true);
      conn.setRequestProperty("Authorization","Bearer "+token);
      conn.setRequestProperty("Content-Type","application/json");
      conn.setFixedLengthStreamingMode(body.length);
      try(OutputStream out=conn.getOutputStream()){out.write(body);}
      int responseCode=conn.getResponseCode();
      if(responseCode!=200){
        p.edit().putString("remote_click_state","RECHAZADO_HTTP_"+responseCode).apply();
        return;
      }
      java.io.ByteArrayOutputStream bytes=new java.io.ByteArrayOutputStream();
      try(InputStream in=conn.getInputStream()){
        byte[] chunk=new byte[512];
        int n;
        while((n=in.read(chunk))!=-1){
          if(bytes.size()+n>4096)throw new org.json.JSONException("Oversized receipt");
          bytes.write(chunk,0,n);
        }
      }
      if(bytes.size()==0)throw new org.json.JSONException("Missing receipt body");
      JSONObject result=new JSONObject(bytes.toString("UTF-8"));
      if(result.optBoolean("accepted",false)){
        String job=result.optString("jobId","");
        p.edit().putLong("last_click_upload_ack_ms",clickAt)
          .putString("remote_click_state",job.isEmpty() ?
            "CLIC_Y_RESPUESTA_RECIBIDOS_SIN_ORDEN" :
            "CLIC_Y_RESPUESTA_VINCULADOS_A_ORDEN")
          .apply();
      }else{
        p.edit().putString("remote_click_state","SERVIDOR_RECHAZO_SECUENCIA").apply();
      }
    }catch(Exception error){
      p.edit().putString("remote_click_state","ERROR: "+error.getClass().getSimpleName()).apply();
    }finally{
      if(conn!=null)conn.disconnect();
    }
  }

}
