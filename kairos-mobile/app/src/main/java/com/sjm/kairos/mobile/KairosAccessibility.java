package com.sjm.kairos.mobile;

import android.accessibilityservice.AccessibilityService;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.Intent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.IntentFilter;
import android.content.pm.ServiceInfo;
import android.net.Uri;
import android.net.ConnectivityManager;
import android.net.Network;
import android.media.AudioManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import java.lang.ref.WeakReference;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Servicio autorizado por el dueño. No lee texto privado ni ejecuta gestos.
 * Excepción controlada: permite verificar un clic exclusivamente en un botón
 * de prueba de esta misma app, por solicitud explícita del dueño.
 * Recibe órdenes limitadas del servidor. La apertura de apps es una solicitud
 * a Android; no garantiza que se haya mostrado una pantalla concreta.
 */
public class KairosAccessibility extends AccessibilityService {
    private static final String SERVICE_CHANNEL="kairos_service_1";
    private static final String ALERT_CHANNEL="kairos_alert_1";
    private static final String SILENT_ALERT_CHANNEL="kairos_voice_silent_1";
    private static volatile WeakReference<KairosAccessibility> connectedService =
        new WeakReference<>(null);
    private static final String LOCAL_TEST_PACKAGE = "com.sjm.kairos.mobile";
    private static final String LOCAL_TEST_VIEW_ID =
        "com.sjm.kairos.mobile:id/kairos_test_target";
    private static final String LOCAL_TEXT_ID="com.sjm.kairos.mobile:id/kairos_text_test_target";
    private static final String LOCAL_BACK_ID="com.sjm.kairos.mobile:id/kairos_back_test_marker";

    /**
     * Prueba opt-in. Nunca ejecuta órdenes remotas ni toca otras apps.
     * Devuelve true SOLO si Android aceptó ACTION_CLICK sobre el control propio.
     * El botón registra por separado la evidencia de que su listener se ejecutó.
     */
    static boolean clickOwnTestTarget() {
        KairosAccessibility service = connectedService.get();
        if (service == null || !service.active ||
            CommandReceiptStore.isPaused(service)) return false;
        AccessibilityNodeInfo root = service.getRootInActiveWindow();
        if (root == null || !LOCAL_TEST_PACKAGE.equals(String.valueOf(root.getPackageName())))
            return false;
        List<AccessibilityNodeInfo> matches = root.findAccessibilityNodeInfosByViewId(
            LOCAL_TEST_VIEW_ID);
        if (matches == null || matches.size() != 1) return false;
        AccessibilityNodeInfo target = matches.get(0);
        if (target == null || !target.isVisibleToUser() ||
            !target.isClickable() || !target.isEnabled() ||
            !LOCAL_TEST_PACKAGE.equals(String.valueOf(target.getPackageName())))
            return false;
        return target.performAction(AccessibilityNodeInfo.ACTION_CLICK);
    }

    /** Solo escribe frase fija en el campo de ensayo de esta misma APK. */
    static boolean fillOwnTestField() {
        KairosAccessibility service=connectedService.get();
        if(service==null||!service.active||CommandReceiptStore.isPaused(service))return false;
        AccessibilityNodeInfo root=service.getRootInActiveWindow();
        if(root==null||!LocalInteractionPolicy.isOwnPackage(String.valueOf(root.getPackageName())))return false;
        List<AccessibilityNodeInfo> found=root.findAccessibilityNodeInfosByViewId(LOCAL_TEXT_ID);
        if(found==null||found.size()!=1)return false;
        AccessibilityNodeInfo target=found.get(0);
        if(target==null||!target.isEnabled()||!target.isVisibleToUser()||
           !target.isEditable()||
           !LocalInteractionPolicy.isOwnPackage(String.valueOf(target.getPackageName())))
           return false;
        android.os.Bundle args=new android.os.Bundle();
        args.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,
            LocalInteractionPolicy.PROOF_TEXT);
        return target.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT,args);
    }

    /** Solo regresa desde pantalla interna identificada de KAIRÓS. */
    static boolean backFromOwnTestScreen() {
        KairosAccessibility service=connectedService.get();
        if(service==null||!service.active||CommandReceiptStore.isPaused(service))return false;
        AccessibilityNodeInfo root=service.getRootInActiveWindow();
        if(root==null||!LocalInteractionPolicy.isOwnPackage(String.valueOf(root.getPackageName())))return false;
        List<AccessibilityNodeInfo> found=root.findAccessibilityNodeInfosByViewId(LOCAL_BACK_ID);
        if(found==null||found.size()!=1||!found.get(0).isVisibleToUser())return false;
        return service.performGlobalAction(AccessibilityService.GLOBAL_ACTION_BACK);
    }

    /** An owner-approved remote click is still confined to the internal KAIRÓS test button. */
    private boolean clickOwnRemoteTarget(){
        LocalInteractionPolicy.armRemoteClick();
        boolean started=clickOwnTestTarget();
        if(!started) LocalInteractionPolicy.cancelRemoteClick();
        return started;
    }
    /** Returns true only when the fixed proof phrase appears in OUR editable test field. */
    private boolean fixedOwnTextIsVisible(){
        AccessibilityNodeInfo root=getRootInActiveWindow();
        if(root==null||!LocalInteractionPolicy.isOwnPackage(
                String.valueOf(root.getPackageName()))) return false;
        List<AccessibilityNodeInfo> matches=root.findAccessibilityNodeInfosByViewId(LOCAL_TEXT_ID);
        if(matches==null||matches.size()!=1)return false;
        AccessibilityNodeInfo field=matches.get(0);
        return field!=null&&field.isEnabled()&&field.isEditable()&&field.isVisibleToUser()&&
            LocalInteractionPolicy.isOwnPackage(String.valueOf(field.getPackageName()))&&
            LocalInteractionPolicy.isProofText(String.valueOf(field.getText()));
    }
    private boolean returnedToOwnMain(){
        AccessibilityNodeInfo root=getRootInActiveWindow();
        if(root==null||!LocalInteractionPolicy.isOwnPackage(
                String.valueOf(root.getPackageName())))return false;
        List<AccessibilityNodeInfo> markers=root.findAccessibilityNodeInfosByViewId(LOCAL_BACK_ID);
        List<AccessibilityNodeInfo> home=root.findAccessibilityNodeInfosByViewId(LOCAL_TEXT_ID);
        return (markers==null||markers.isEmpty())&&home!=null&&!home.isEmpty();
    }
    private void verifyOwnLocalAction(String key,String id,String action,int attempt){
        handler.postDelayed(()->{
            if(!active||!verifyingForeground)return;
            boolean success=false;
            try{
                if("click".equals(action))success=LocalInteractionPolicy.remoteClickWasConfirmed();
                else if("write".equals(action))success=fixedOwnTextIsVisible();
                else if("back".equals(action))success=returnedToOwnMain();
            }catch(RuntimeException ignored){}
            if(success){
                verifyingForeground=false;
                storeAndConfirm(key,id,"completed",
                    "OWN_APP_"+action.toUpperCase(java.util.Locale.ROOT)+
                    "_VERIFIED: control restringido dentro de KAIRÓS");
            } else if(attempt<6) {
                verifyOwnLocalAction(key,id,action,attempt+1);
            }else{
                verifyingForeground=false;
                storeAndConfirm(key,id,"failed",
                    "OWN_APP_TEST_NOT_VERIFIED: control propio no visible o no confirmado");
            }
        },attempt==0?350L:350L);
    }

    /** Own-package-only activation before server-origin local proof.
     * Other apps, screens, user data and forms remain inaccessible.
     * BACK never force-opens MainActivity; it requires the private marker. */
    private void startRemoteOwnAppTest(String key,String commandId,JSONObject command) {
        JSONObject body=command.optJSONObject("payload");
        String action=body==null?"":body.optString("action","");
        if(!("click".equals(action)||"write".equals(action)||"back".equals(action))) {
            storeAndConfirm(key,commandId,"failed","OWN_APP_ACTION_NOT_ALLOWED");
            return;
        }
        verifyingForeground=true;
        try {
            // Only the owner-authorized KAIRÓS package may become foreground.
            Intent own=getPackageManager().getLaunchIntentForPackage(LOCAL_TEST_PACKAGE);
            if(own==null)throw new IllegalStateException("OWN_APP_LAUNCH_UNAVAILABLE");
            own.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                |Intent.FLAG_ACTIVITY_REORDER_TO_FRONT
                |Intent.FLAG_ACTIVITY_SINGLE_TOP);
            startActivity(own);
        }catch(RuntimeException e){
            verifyingForeground=false;
            storeAndConfirm(key,commandId,"failed",
                "OWN_APP_FOREGROUND_LAUNCH_DENIED: "+e.getClass().getSimpleName());
            return;
        }
        handler.postDelayed(()->{
            if(!active || !verifyingForeground)return;
            try {
                if("back".equals(action)) {
                    // BACK is confined to the explicitly created private KAIRÓS test screen.
                    AccessibilityNodeInfo root=getRootInActiveWindow();
                    if(root==null || !LocalInteractionPolicy.isOwnPackage(
                        String.valueOf(root.getPackageName()))) {
                        verifyingForeground=false;
                        storeAndConfirm(key,commandId,"failed","OWN_APP_FOREGROUND_REQUIRED");
                        return;
                    }
                    Intent safeScreen=new Intent(this,SafeBackTestActivity.class);
                    safeScreen.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(safeScreen);
                    handler.postDelayed(()->runRemoteOwnTestStep(key,commandId,command,action),650L);
                }else {
                    prepareOwnTargetVisibility(action);
                    handler.postDelayed(()->runRemoteOwnTestStep(key,commandId,command,action),450L);
                }
            }catch(RuntimeException e) {
                verifyingForeground=false;
                storeAndConfirm(key,commandId,"failed",
                    "OWN_APP_PREPARATION_FAILED: "+e.getClass().getSimpleName());
            }
        },1200L);
    }
    /** Scroll a matched KAIRÓS-only test widget into view, if necessary. */
    private void prepareOwnTargetVisibility(String action) {
        AccessibilityNodeInfo root=getRootInActiveWindow();
        if(root==null || !LocalInteractionPolicy.isOwnPackage(
            String.valueOf(root.getPackageName())))return;
        final String id="click".equals(action)?LOCAL_TEST_VIEW_ID:LOCAL_TEXT_ID;
        List<AccessibilityNodeInfo> matches=root.findAccessibilityNodeInfosByViewId(id);
        if(matches!=null&&matches.size()==1) {
            AccessibilityNodeInfo target=matches.get(0);
            if(target!=null&&!target.isVisibleToUser())
                target.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_SHOW_ON_SCREEN.getId());
        }
    }
    private String ownTestFailureReason(String action){
        AccessibilityNodeInfo root=getRootInActiveWindow();
        if(root==null)return "OWN_APP_NO_ACTIVE_WINDOW";
        if(!LocalInteractionPolicy.isOwnPackage(String.valueOf(root.getPackageName())))
            return "OWN_APP_NOT_FOREGROUND";
        String id="click".equals(action)?LOCAL_TEST_VIEW_ID:
                  "write".equals(action)?LOCAL_TEXT_ID:LOCAL_BACK_ID;
        List<AccessibilityNodeInfo> matches=root.findAccessibilityNodeInfosByViewId(id);
        if(matches==null||matches.size()!=1)return "OWN_APP_TARGET_NOT_FOUND";
        AccessibilityNodeInfo target=matches.get(0);
        if(target==null||!target.isEnabled())return "OWN_APP_TARGET_DISABLED";
        if(!target.isVisibleToUser())return "OWN_APP_TARGET_NOT_VISIBLE";
        return "OWN_APP_ACCESSIBILITY_ACTION_DENIED";
    }
    private void runRemoteOwnTestStep(
        String key,String commandId,JSONObject command,String action) {
        if(!active||!verifyingForeground)return;
        try {
            executeCommand(command);
            verifyOwnLocalAction(key,commandId,action,0);
        }catch(Exception ex){
            verifyingForeground=false;
            String reason=ownTestFailureReason(action);
            storeAndConfirm(key,commandId,"failed",reason);
        }
    }

    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private final Handler handler=new Handler(Looper.getMainLooper());
    private volatile long lastRegistered=0L;
    private volatile boolean active=false;
    private final AtomicBoolean bridgeInFlight=new AtomicBoolean(false);
    private volatile boolean verifyingForeground=false;
    private ConnectivityManager connectivityManager;
    private ConnectivityManager.NetworkCallback networkCallback;
    private BroadcastReceiver unlockReceiver;

    /** Recupera el sondeo al desbloquear, sin leer pantalla ni generar avisos. */
    private void watchUnlock() {
        if (unlockReceiver != null) return;
        BroadcastReceiver receiver = new BroadcastReceiver() {
            @Override public void onReceive(Context context, Intent intent) {
                if (active && intent != null && Intent.ACTION_USER_PRESENT.equals(intent.getAction()))
                    requestBridge();
            }
        };
        try {
            registerReceiver(receiver, new IntentFilter(Intent.ACTION_USER_PRESENT));
            unlockReceiver = receiver;
        } catch (RuntimeException ignored) {
            // El sondeo periódico sigue siendo el respaldo.
        }
    }
    private void stopWatchingUnlock() {
        if (unlockReceiver == null) return;
        try { unregisterReceiver(unlockReceiver); } catch (RuntimeException ignored) {}
        unlockReceiver = null;
    }

    /** Evita acumular consultas a la red si Android retrasa un ciclo. */
    private void requestBridge() {
        if(!active || !bridgeInFlight.compareAndSet(false,true)) return;
        try {
            io.execute(() -> {
                try { if(active)runBridge(); }
                finally { bridgeInFlight.set(false); }
            });
        } catch(RejectedExecutionException ignored) {
            bridgeInFlight.set(false);
        }
    }
    /** Consulta inmediatamente cuando Android vuelve a tener red por defecto. */
    private void watchConnectivity() {
        connectivityManager=getSystemService(ConnectivityManager.class);
        if(connectivityManager==null)return;
        ConnectivityManager.NetworkCallback callback=new ConnectivityManager.NetworkCallback() {
            @Override public void onAvailable(Network network) {
                lastRegistered=0L;
                requestBridge();
            }
        };
        try {
            connectivityManager.registerDefaultNetworkCallback(callback);
            networkCallback=callback;
        } catch(RuntimeException ex) {
            // Si Android limita los callbacks, queda el temporizador como respaldo.
            CommandReceiptStore.mark(this,"Monitor de red no disponible; consulta periódica activa");
        }
    }
    private void stopWatchingConnectivity() {
        if(connectivityManager!=null && networkCallback!=null) {
            try {connectivityManager.unregisterNetworkCallback(networkCallback);}
            catch(RuntimeException ignored) {}
            networkCallback=null;
        }
    }
    private final Runnable tick=new Runnable() {
        @Override public void run() {
            if(!active)return;
            requestBridge();
            handler.postDelayed(this,45_000L);
        }
    };
    @Override protected void onServiceConnected() {
        super.onServiceConnected();
        active=true;
        connectedService = new WeakReference<>(this);
        NotificationManager manager=getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(SERVICE_CHANNEL,
            "Estado de KAIRÓS",NotificationManager.IMPORTANCE_LOW));
        manager.createNotificationChannel(new NotificationChannel(ALERT_CHANNEL,
            "Avisos de KAIRÓS",NotificationManager.IMPORTANCE_HIGH));
        // Mientras hay una llamada o conversación de voz, entregar avisos sin tono.
        // Preserve any existing owner-configured channel. Only set defaults on first creation.
        if(manager.getNotificationChannel(SILENT_ALERT_CHANNEL)==null){
            NotificationChannel quiet=new NotificationChannel(SILENT_ALERT_CHANNEL,
                "Avisos silenciosos durante conversaciones",NotificationManager.IMPORTANCE_LOW);
            quiet.setSound(null,null);
            quiet.enableVibration(false);
            quiet.enableLights(false);
            manager.createNotificationChannel(quiet);
        }
        Notification notification=new Notification.Builder(this,SERVICE_CHANNEL)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle("KAIRÓS Móvil activo")
            .setContentText("Enlace privado con SJM CONTROL 360")
            .setOngoing(true).build();
        try {
            if(Build.VERSION.SDK_INT>=29) {
                startForeground(101,notification,ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
            } else startForeground(101,notification);
        } catch(Exception e) {
            // Un latido exitoso no demuestra que Android haya permitido el
            // servicio en primer plano. Conservar evidencia local sin secretos.
            CommandReceiptStore.markBridge(this,
                "FOREGROUND_START_FAILED_"+e.getClass().getSimpleName());
            CommandReceiptStore.mark(this,
                "Servicio activo sin primer plano confirmado; Android: "
                + e.getClass().getSimpleName());
        }
        CommandReceiptStore.mark(this, "Servicio KAIRÓS habilitado en Accesibilidad");
        watchConnectivity();
        watchUnlock();
        handler.postDelayed(tick,1000L);
    }
    /** Evita interrumpir llamadas o clases por voz. La orden queda en
     * queued en Supabase para ser recogida al terminar la comunicación.
     * No se envía un ACK received hasta que el teléfono esté disponible. */
    private boolean hasActiveCommunication() {
        AudioManager audioManager=getSystemService(AudioManager.class);
        if(audioManager==null) return true; // conservador: sin estado confiable, no intervenir
        int mode=audioManager.getMode();
        return mode==AudioManager.MODE_IN_CALL ||
               mode==AudioManager.MODE_IN_COMMUNICATION;
    }
    private void runBridge() {
        String key=SecretStore.load(this);
        if(key==null) {
            CommandReceiptStore.markBridge(this,"NO_DEVICE_KEY");
            return;
        }
        if(CommandReceiptStore.isPaused(this)) {
            CommandReceiptStore.markBridge(this,"OWNER_PAUSED");
            return;
        }
        String stage="REGISTRATION";
        try {
            retryPendingAck(key);
            if (CommandReceiptStore.getPending(this) != null) {
                CommandReceiptStore.markBridge(this,"FINAL_ACK_PENDING");
                return;
            }
            if (verifyingForeground) {
                CommandReceiptStore.markBridge(this,"FOREGROUND_PROOF_RUNNING");
                return;
            }
            long now=System.currentTimeMillis();
            if(now-lastRegistered>8*60_000L){
                JSONArray capabilities=new JSONArray();
                capabilities.put("notify");capabilities.put("open_app");capabilities.put("open_url");
                capabilities.put("app_workflow"); // Active only in this corrected APK.
                JSONObject registration=new JSONObject()
                    .put("action","register").put("version",1)
                    .put("appVersion",getPackageManager().getPackageInfo(getPackageName(),0).versionName)
                    .put("capabilities",capabilities);
                JSONObject registered=BridgeHttp.call("/_api/kairos/phone_executor","POST",registration,key);
                if (!registered.optBoolean("ok",false)) throw new IllegalStateException("Registro no confirmado");
                lastRegistered=now;
            }
            // No detener TODO el enlace durante sesiones de voz: las notificaciones
            // pueden recibirse sin interrumpir la conversación. Las acciones que
            // cambian de pantalla siguen prohibidas mientras esté activa.
            boolean voiceBusy=hasActiveCommunication();
            if(voiceBusy)
                CommandReceiptStore.markBridge(this,"VOICE_POLL_SAFE_ONLY");
            stage="POLL";
            // The authenticated server rejects new screen jobs while busy.
            JSONObject pending=BridgeHttp.call("/_api/kairos/phone_command_poll","GET",null,key,voiceBusy);
            if(!pending.optBoolean("ok",false)) {
                CommandReceiptStore.markBridge(this,"POLL_REJECTED");
                return;
            }
            if(!pending.optBoolean("shouldExecute",false)) {
                CommandReceiptStore.markBridge(this,"POLL_EMPTY");
                return;
            }
            JSONObject command=pending.optJSONObject("command");
            if(command==null) {
                CommandReceiptStore.markBridge(this,"POLL_MISSING_COMMAND");
                return;
            }
            String commandId=command.optString("id","");
            if(!commandId.matches("[0-9a-fA-F-]{36}")) {
                CommandReceiptStore.markBridge(this,"POLL_BAD_COMMAND_ID");
                return;
            }
            CommandReceiptStore.markBridge(this,
                "POLL_OFFERED_"+command.optString("type","unknown")+"_"+commandId.substring(0,8));
            // During voice, external app/url actions remain deferred. An approved
            // own-KAIRÓS local test can run; it may foreground only our APK.
            if(hasActiveCommunication() && !VoiceActionPolicy.allowedDuringCommunication(command.optString("type",""))){
                CommandReceiptStore.markBridge(this,"VOICE_BUSY_DEFERRED_"+commandId.substring(0,8));
                CommandReceiptStore.mark(this,"Acción de pantalla pospuesta hasta terminar voz");
                return;
            }
            stage="ACK_RECEIVED_"+commandId.substring(0,8);
            CommandReceiptStore.markBridge(this,stage+"_REQUEST");
            JSONObject ack=new JSONObject().put("commandId",commandId).put("result","received");
            JSONObject received=BridgeHttp.call("/_api/kairos/phone_command_ack","POST",ack,key);
            if (!received.optBoolean("ok",false)) throw new IllegalStateException("Recepción no confirmada");
            CommandReceiptStore.markBridge(this,"ACK_RECEIVED_ACCEPTED_"+commandId.substring(0,8));
            CommandReceiptStore.mark(this, "Orden " + command.optString("type") + " recibida; ejecutando");
            handler.post(()->{
                try {
                    if("local_test".equals(command.optString("type",""))) {
                        startRemoteOwnAppTest(key,commandId,command);
                        return;
                    }
                    if("app_workflow".equals(command.optString("type",""))) {
                        JSONObject body=command.optJSONObject("payload");
                        String target=body==null?"":body.optString("package","");
                        if(!AppWorkflowEngine.validate(body) || !SjmNavigationPolicy.isAllowedApp(target)) {
                            storeAndConfirm(key,commandId,"failed","WORKFLOW_NOT_AUTHORIZED");
                            return;
                        }
                        verifyingForeground=true;
                        AppWorkflowEngine.start(this,handler,body,(ok,receipt)->{
                            verifyingForeground=false;
                            storeAndConfirm(key,commandId,ok?"completed":"failed",receipt);
                        });
                        return;
                    }
                    if("notify".equals(command.optString("type",""))) {
                        startVerifiedNotification(key,commandId,command.optJSONObject("payload"));
                        return;
                    }
                    String result=executeCommand(command);
                    if("open_app".equals(command.optString("type",""))) {
                        JSONObject body=command.optJSONObject("payload");
                        String expected=body==null?"":body.optString("package","");
                        if(!ForegroundProofPolicy.isAllowedExpected(expected)) {
                            storeAndConfirm(key,commandId,"failed","APP_FOREGROUND_POLICY_DENIED");
                            return;
                        }
                        verifyingForeground=true;
                        verifyAppForeground(key,commandId,expected,0);
                        return;
                    }
                    if("open_url".equals(command.optString("type",""))) {
                        JSONObject body=command.optJSONObject("payload");
                        String expected=body==null?"":body.optString("url","");
                        verifyingForeground=true;
                        verifyOwnedChromeDestination(key,commandId,expected,0);
                        return;
                    }
                    storeAndConfirm(key,commandId,"completed",result);
                } catch(Exception e) {
                    String reason;
                    if(e instanceof IllegalStateException &&
                       "Notificaciones deshabilitadas en Android".equals(e.getMessage()))
                        reason="NOTIFICATIONS_DISABLED: habilitar permiso de avisos en Android";
                    else if(e instanceof IllegalStateException &&
                        "Aviso suspendido durante comunicación activa".equals(e.getMessage()))
                        reason="CALL_ACTIVE: aviso no presentado durante comunicación";
                    else reason="Acción no ejecutada: "+e.getClass().getSimpleName();
                    storeAndConfirm(key,commandId,"failed",reason);
                }
            });
        }catch(Exception e) {
            // No confundir la conexión del latido con un ACK del dispositivo.
            // No almacenar payloads, contraseñas o tokens en el diagnóstico.
            CommandReceiptStore.markBridge(this,
                stage+"_FAILED_"+e.getClass().getSimpleName());
            CommandReceiptStore.mark(this,
                "CONTROL 360: etapa "+stage+" falló ("+e.getClass().getSimpleName()+")");
        }
    }
    /** Confirma únicamente que el paquete solicitado está visible.
     * Jamás lee texto, contraseñas, formularios ni contenido de otras apps. */
    private void verifyAppForeground(String key,String commandId,String expected,int attempt) {
        handler.postDelayed(()->{
            if(!active || !verifyingForeground) return;
            String visible="";
            try {
                AccessibilityNodeInfo root=getRootInActiveWindow();
                if(root!=null && root.getPackageName()!=null)
                    visible=String.valueOf(root.getPackageName());
            }catch(RuntimeException ignored) {
                // No reclamar éxito si Android niega acceso a la ventana.
            }
            if(ForegroundProofPolicy.matches(expected,visible)) {
                verifyingForeground=false;
                storeAndConfirm(key,commandId,"completed",
                    "APP_FOREGROUND_CONFIRMED: paquete "+expected+" visible por Accesibilidad");
                return;
            }
            if(attempt<8) {
                verifyAppForeground(key,commandId,expected,attempt+1);
            } else {
                verifyingForeground=false;
                storeAndConfirm(key,commandId,"failed",
                    "APP_FOREGROUND_NOT_CONFIRMED: "+expected+" no visible");
            }
        },attempt==0?950L:650L);
    }
    /** Only compare the approved address locally. Never export browsing history or page text. */
    private void verifyOwnedChromeDestination(String key,String commandId,String expected,int attempt){
        handler.postDelayed(()->{
            if(!active || !verifyingForeground)return;
            if(CommandReceiptStore.isPaused(this) || hasActiveCommunication()){
                verifyingForeground=false;
                storeAndConfirm(key,commandId,"failed","OWNED_URL_VERIFICATION_INTERRUPTED");
                return;
            }
            boolean addressMatched=false,webContent=false;
            try{
                AccessibilityNodeInfo root=getRootInActiveWindow();
                if(root!=null && "com.android.chrome".equals(String.valueOf(root.getPackageName()))){
                    List<AccessibilityNodeInfo> bars=root.findAccessibilityNodeInfosByViewId("com.android.chrome:id/url_bar");
                    if(bars!=null && bars.size()==1){
                        AccessibilityNodeInfo bar=bars.get(0);
                        if(bar!=null && bar.isVisibleToUser() && !bar.isPassword() &&
                            !bar.isFocused() && "com.android.chrome".equals(String.valueOf(bar.getPackageName())))
                            addressMatched=OwnedUrlProofPolicy.matches(expected,bar.getText()==null?"":bar.getText().toString());
                    }
                    java.util.ArrayDeque<AccessibilityNodeInfo> nodes=new java.util.ArrayDeque<>();
                    nodes.add(root);
                    for(int checked=0;!nodes.isEmpty() && checked<350;checked++){
                        AccessibilityNodeInfo n=nodes.removeFirst();
                        if(!"com.android.chrome".equals(String.valueOf(n.getPackageName())) || n.isPassword())continue;
                        if(n.isVisibleToUser() && "android.webkit.WebView".equals(String.valueOf(n.getClassName()))){
                            webContent=true;break;
                        }
                        for(int i=0;i<n.getChildCount();i++){
                            AccessibilityNodeInfo child=n.getChild(i);
                            if(child!=null)nodes.addLast(child);
                        }
                    }
                }
            }catch(RuntimeException ignored){addressMatched=false;webContent=false;}
            if(addressMatched && webContent){
                verifyingForeground=false;
                storeAndConfirm(key,commandId,"completed","OWNED_URL_ADDRESS_AND_WEBVIEW_OBSERVED_CONTENT_UNVERIFIED");
                return;
            }
            if(attempt<10){verifyOwnedChromeDestination(key,commandId,expected,attempt+1);return;}
            verifyingForeground=false;
            storeAndConfirm(key,commandId,"failed",addressMatched?"OWNED_URL_WEB_CONTENT_UNVERIFIED":"OWNED_URL_DESTINATION_UNVERIFIED");
        },attempt==0?1200L:650L);
    }

    /** Guarda un recibo duradero ANTES de intentar enviarlo por la red. */
    private void storeAndConfirm(String key,String commandId,String result,String detail) {
        String limited=detail==null?"":detail.substring(0,Math.min(detail.length(),280));
        boolean stored=CommandReceiptStore.save(this,commandId,result,limited);
        CommandReceiptStore.mark(this,stored
           ? "Resultado local guardado; confirmando con CONTROL 360"
           : "No se pudo guardar el resultado; confirmando con CONTROL 360");
        try {
            io.execute(()->{
                if(stored) {
                    retryPendingAck(key);
                    return;
                }
                try {
                    JSONObject finished=new JSONObject().put("commandId",commandId)
                        .put("result",result).put("message",limited);
                    JSONObject response=BridgeHttp.call(
                        "/_api/kairos/phone_command_ack","POST",finished,key);
                    if(!response.optBoolean("ok",false))
                        throw new IllegalStateException("Acuse no confirmado");
                    CommandReceiptStore.mark(this,"Resultado confirmado por CONTROL 360");
                }catch(Exception ignored) {
                    CommandReceiptStore.mark(this,"Confirmación remota pendiente");
                }
            });
        }catch(RejectedExecutionException ignored) {
            CommandReceiptStore.mark(this,"Conexión interrumpida; resultado pendiente");
        }
    }

    private void retryPendingAck(String key) {
        JSONObject receipt = CommandReceiptStore.getPending(this);
        if (receipt == null) return;
        try {
            JSONObject request = new JSONObject()
                .put("commandId", receipt.getString("commandId"))
                .put("result", receipt.getString("result"))
                .put("message", receipt.optString("message", ""));
            JSONObject response = BridgeHttp.call("/_api/kairos/phone_command_ack", "POST", request, key);
            if (response.optBoolean("ok", false)) {
                CommandReceiptStore.clear(this);
                CommandReceiptStore.mark(this, "Resultado confirmado por CONTROL 360");
            }
        } catch(Exception e) {
            CommandReceiptStore.mark(this, "Esperando conexión para confirmar resultado");
        }
    }

    /** One notification per server job, with local OS registration evidence only. */
    private void startVerifiedNotification(String key,String commandId,JSONObject payload){
        NotificationManager manager=getSystemService(NotificationManager.class);
        if(manager==null || !manager.areNotificationsEnabled()){
            storeAndConfirm(key,commandId,"failed","NOTIFICATIONS_DISABLED");return;
        }
        if(payload==null){storeAndConfirm(key,commandId,"failed","NOTIFICATION_PAYLOAD_INVALID");return;}
        String message=payload.optString("message","");
        if(message.length()<3 || message.length()>280){
            storeAndConfirm(key,commandId,"failed","NOTIFICATION_PAYLOAD_INVALID");return;
        }
        boolean silent=hasActiveCommunication();
        String channel=silent?SILENT_ALERT_CHANNEL:ALERT_CHANNEL;
        NotificationChannel configured=manager.getNotificationChannel(channel);
        if(configured==null || configured.getImportance()==NotificationManager.IMPORTANCE_NONE){
            storeAndConfirm(key,commandId,"failed","NOTIFICATION_CHANNEL_DISABLED");return;
        }
        if(silent)CommandReceiptStore.markBridge(this,"VOICE_NOTIFY_SILENT");
        String tag=OwnNotificationProof.tag(commandId);
        Notification n=new Notification.Builder(this,channel)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle("KAIRÓS 360 · Aviso")
            .setContentText(message)
            .setStyle(new Notification.BigTextStyle().bigText(message))
            .setOnlyAlertOnce(true)
            .setVisibility(Notification.VISIBILITY_PRIVATE)
            .setPublicVersion(new Notification.Builder(this,channel)
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle("KAIRÓS 360 · Aviso")
                .setContentText("Abra el dispositivo para consultar el aviso.")
                .build())
            .setAutoCancel(true).build();
        verifyingForeground=true;
        try{
            manager.notify(tag,OwnNotificationProof.ID,n);
            verifyPostedNotification(key,commandId,tag,channel,0);
        }catch(RuntimeException e){
            verifyingForeground=false;
            storeAndConfirm(key,commandId,"failed","NOTIFICATION_POST_REJECTED");
        }
    }
    private void verifyPostedNotification(String key,String commandId,String tag,String channel,int attempt){
        handler.postDelayed(()->{
            if(!active || !verifyingForeground)return;
            try{
                NotificationManager manager=getSystemService(NotificationManager.class);
                if(manager!=null && manager.areNotificationsEnabled()){
                    for(android.service.notification.StatusBarNotification item:manager.getActiveNotifications()){
                        if(OwnNotificationProof.matches(getPackageName(),tag,channel,
                           item.getPackageName(),item.getTag(),item.getId(),item.getNotification().getChannelId())){
                            verifyingForeground=false;
                            storeAndConfirm(key,commandId,"completed","OWN_NOTIFICATION_OS_REGISTERED_USER_VIEW_UNVERIFIED");return;
                        }
                    }
                }
            }catch(RuntimeException ignored){}
            if(attempt<4){verifyPostedNotification(key,commandId,tag,channel,attempt+1);return;}
            verifyingForeground=false;
            storeAndConfirm(key,commandId,"failed","NOTIFICATION_REQUESTED_OS_REGISTRATION_UNVERIFIED");
        },350L);
    }

    private String executeCommand(JSONObject command) throws Exception {
        String type=command.optString("type","");
        JSONObject payload=command.optJSONObject("payload");
        if(payload==null)throw new SecurityException("Sin datos");
        if(type.equals("open_app")){
            String pkg=payload.optString("package","");
            if(!SjmNavigationPolicy.isAllowedApp(pkg))
                throw new SecurityException("Aplicación no autorizada");
            Intent open=getPackageManager().getLaunchIntentForPackage(pkg);
            if(open==null)throw new IllegalStateException("Aplicación no instalada o no visible");
            open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            startActivity(open);
            return "Apertura solicitada a Android; pantalla no comprobada";
        }
        if(type.equals("open_url")){
            Uri uri=Uri.parse(payload.optString("url",""));
            if(!SjmNavigationPolicy.isAllowedUrl(uri.toString()))
                throw new SecurityException("Página no autorizada");
            Intent open=new Intent(Intent.ACTION_VIEW,uri);
            open.setPackage("com.android.chrome");
            open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(open);
            return "Enlace SJM enviado a Android; pantalla no comprobada";
        }
        if(type.equals("local_test")){
            String action=payload.optString("action","");
            if("click".equals(action)){
                if(!clickOwnRemoteTarget())throw new IllegalStateException("Botón KAIRÓS no visible");
                return "LOCAL_CLICK_REQUESTED_NOT_YET_PROVED";
            }
            if("write".equals(action)){
                if(!fillOwnTestField())throw new IllegalStateException("Campo KAIRÓS no visible");
                return "LOCAL_WRITE_REQUESTED_NOT_YET_PROVED";
            }
            if("back".equals(action)){
                if(!backFromOwnTestScreen())throw new IllegalStateException("Pantalla de prueba KAIRÓS no visible");
                return "LOCAL_BACK_REQUESTED_NOT_YET_PROVED";
            }
            throw new SecurityException("Prueba local no autorizada");
        }
        throw new SecurityException("Comando no autorizado");
    }
    @Override public void onAccessibilityEvent(AccessibilityEvent event) {
        // Ignore all events except the currently authorized Chrome scroll proof.
        try { AppWorkflowEngine.observeScrollEvent(event); } catch(RuntimeException ignored) {}
    }
    @Override public void onInterrupt() {
        CommandReceiptStore.markBridge(this,"ACCESSIBILITY_INTERRUPTED");
    }
    @Override public boolean onUnbind(Intent intent) {
        CommandReceiptStore.markBridge(this,"ACCESSIBILITY_UNBOUND");
        active=false;stopWatchingConnectivity();stopWatchingUnlock();connectedService.clear();handler.removeCallbacks(tick);io.shutdownNow();
        return super.onUnbind(intent);
    }
    @Override public void onDestroy() {
        CommandReceiptStore.markBridge(this,"ACCESSIBILITY_DESTROYED");
        active=false;stopWatchingConnectivity();stopWatchingUnlock();connectedService.clear();handler.removeCallbacks(tick);io.shutdownNow();
        super.onDestroy();
    }
}
