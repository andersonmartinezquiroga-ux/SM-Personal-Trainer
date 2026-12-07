package com.sjm.kairos.mobile;

import android.app.Activity;
import android.media.AudioAttributes;
import android.media.AudioManager;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;
import java.util.Locale;
import java.util.Set;
import java.util.UUID;
import java.util.function.Consumer;

/** Explicit local diagnostic only. No remote command, microphone or paid provider. */
final class LocalVoiceDiagnostic {
    private final Activity activity;
    private final Consumer<String> feedback;
    private TextToSpeech engine;
    private boolean ready, closed, foreground;
    private String active;
    private String pendingText;
    LocalVoiceDiagnostic(Activity activity, Consumer<String> feedback) {
        this.activity=activity; this.feedback=feedback;
    }
    void resume(){foreground=true;}
    private boolean safeToSpeak(){
        AudioManager am=activity.getSystemService(AudioManager.class);
        return foreground && !closed && !CommandReceiptStore.isPaused(activity)
            && am!=null && am.getMode()==AudioManager.MODE_NORMAL && !am.isMusicActive();
    }
    void test(){say("Kairós Control tres sesenta. Prueba local de voz.");}
    void say(String message){
        if(message==null || message.isEmpty() || message.length()>500)return;
        if(!safeToSpeak()){feedback.accept("Prueba bloqueada: conversación, audio activo, pausa o estado no disponible.");return;}
        pendingText=message;
        if(engine!=null){
            if(ready) speak(); else feedback.accept("Inicializando voz local...");
            return;
        }
        feedback.accept("Buscando voz española instalada en Android...");
        try {
            engine=new TextToSpeech(activity,status->activity.runOnUiThread(()->{
                if(closed || engine==null)return;
                if(status!=TextToSpeech.SUCCESS){feedback.accept("Motor de voz no disponible.");release();return;}
                ready=true;
                if(pendingText!=null && safeToSpeak())speak();
            }));
        } catch(RuntimeException ex){feedback.accept("No se pudo iniciar el motor local.");release();}
    }
    private void speak(){
        if(!safeToSpeak() || pendingText==null)return;
        String message=pendingText;pendingText=null;
        try{
            Set<Voice> voices=engine.getVoices();
            Voice chosen=null;
            if(voices!=null)for(Voice v:voices){
                if(v==null || v.isNetworkConnectionRequired() || ! "es".equals(v.getLocale().getLanguage())
                    || (v.getFeatures()!=null && v.getFeatures().contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED)))continue;
                if(chosen==null || ("CO".equals(v.getLocale().getCountry()) && !"CO".equals(chosen.getLocale().getCountry()))
                    || (v.getLocale().getCountry().equals(chosen.getLocale().getCountry()) && v.getName().compareTo(chosen.getName())<0)) chosen=v;
            }
            if(chosen==null || engine.setVoice(chosen)!=TextToSpeech.SUCCESS){
                feedback.accept("No hay una voz española local instalada. No se usará voz de red.");return;
            }
            engine.setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build());
            engine.setSpeechRate(0.95f);
            engine.stop();
            final String id=UUID.randomUUID().toString();
            active=id;
            engine.setOnUtteranceProgressListener(new UtteranceProgressListener(){
                @Override public void onStart(String key){report(key,"Android inició la síntesis local.");}
                @Override public void onDone(String key){report(key,"Android terminó la síntesis. Confirme si escuchó la frase; no demuestra voz Spruce.");}
                @Override public void onError(String key){report(key,"Android informó un error de síntesis.");}
            });
            if(engine.speak(message,TextToSpeech.QUEUE_FLUSH,null,id)!=TextToSpeech.SUCCESS){
                active=null;feedback.accept("Android rechazó la solicitud de voz.");
            }else feedback.accept("Prueba solicitada al motor local; esperando su resultado.");
        }catch(RuntimeException ex){stop();feedback.accept("No se pudo ejecutar la prueba local.");}
    }
    private void report(String key,String message){
        activity.runOnUiThread(()->{if(!closed && foreground && key!=null && key.equals(active))feedback.accept(message);});
    }
    void stop(){pendingText=null;active=null;if(engine!=null)try{engine.stop();}catch(RuntimeException ignored){}}
    void pause(){foreground=false;stop();}
    private void release(){stop();ready=false;if(engine!=null){try{engine.shutdown();}catch(RuntimeException ignored){}engine=null;}}
    void close(){closed=true;foreground=false;release();}
}
