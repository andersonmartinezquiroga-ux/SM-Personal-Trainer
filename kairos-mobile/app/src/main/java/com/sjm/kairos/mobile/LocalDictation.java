package com.sjm.kairos.mobile;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.media.AudioManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import java.util.ArrayList;
import java.util.function.Consumer;

/** Tap-to-listen only, on-device recognition only, no recording saved by this app. */
final class LocalDictation {
    static final int PERMISSION_REQUEST=741;
    private final Activity activity;
    private final Consumer<String> status, transcript;
    private final Handler handler=new Handler(Looper.getMainLooper());
    private SpeechRecognizer recognizer;
    private boolean foreground;
    private final Runnable timeout;
    LocalDictation(Activity activity,Consumer<String> status,Consumer<String> transcript){
        this.activity=activity;this.status=status;this.transcript=transcript;
        this.timeout=()->{cancel();this.status.accept("Tiempo de dictado agotado. Pulse escuchar nuevamente.");};
    }
    void resume(){foreground=true;}
    void pause(){foreground=false;cancel();}
    void listen(){
        cancel();
        AudioManager am=activity.getSystemService(AudioManager.class);
        if(!foreground || am==null || am.getMode()!=AudioManager.MODE_NORMAL || am.isMusicActive()){
            status.accept("Dictado bloqueado durante otra conversación o audio activo.");return;
        }
        try {
        if(Build.VERSION.SDK_INT<31 || !SpeechRecognizer.isOnDeviceRecognitionAvailable(activity)){
            status.accept("Reconocimiento local no disponible. Escriba su consulta; no se usará reconocimiento de red.");return;
        }
        if(activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED){
            activity.requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO},PERMISSION_REQUEST);
            status.accept("Autorice el micrófono y pulse ESCUCHAR nuevamente.");return;
        }
            final SpeechRecognizer current=SpeechRecognizer.createOnDeviceSpeechRecognizer(activity);
            recognizer=current;
            current.setRecognitionListener(new RecognitionListener(){
                private boolean active(){return foreground && recognizer==current;}
                public void onReadyForSpeech(Bundle b){if(active())status.accept("Escuchando...");}
                public void onBeginningOfSpeech(){}
                public void onRmsChanged(float rms){}
                public void onBufferReceived(byte[] bytes){}
                public void onEndOfSpeech(){if(active())status.accept("Procesando voz local...");}
                public void onError(int error){if(active()){cancel();status.accept("Dictado no disponible o incompleto (código "+error+"). Intente de nuevo o escriba.");}}
                public void onResults(Bundle b){
                    if(!active())return;
                    ArrayList<String> list=b==null?null:b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                    String value=list==null||list.isEmpty()?"":list.get(0);
                    cancel();
                    if(value==null||value.trim().isEmpty()){status.accept("No se reconoció texto.");return;}
                    transcript.accept(value.length()>280?value.substring(0,280):value);
                    status.accept("Texto reconocido. Revíselo y pulse RESPONDER.");
                }
                public void onPartialResults(Bundle b){}
                public void onEvent(int event,Bundle b){}
            });
            Intent request=new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
            request.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
            request.putExtra(RecognizerIntent.EXTRA_LANGUAGE,"es-CO");
            request.putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE,true);
            request.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS,false);
            request.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS,1);
            current.startListening(request);
            handler.postDelayed(timeout,20000L);
            status.accept("Iniciando dictado local...");
        }catch(RuntimeException ex){cancel();status.accept("No se pudo iniciar el reconocimiento local. Puede escribir.");}
    }
    void cancel(){
        handler.removeCallbacks(timeout);
        SpeechRecognizer old=recognizer;recognizer=null;
        if(old!=null){try{old.cancel();}catch(RuntimeException ignored){}try{old.destroy();}catch(RuntimeException ignored){}}
    }
}
