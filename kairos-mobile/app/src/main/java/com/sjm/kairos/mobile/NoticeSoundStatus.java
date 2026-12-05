package com.sjm.kairos.mobile;
/** Configuration only: never claims sound, speech, headset or human perception. */
final class NoticeSoundStatus {
    private NoticeSoundStatus(){}
    static String describe(boolean enabled,int normal,boolean sound,boolean vibrate,
                           int silent,boolean silentSound,boolean silentVibrate){
        if(!enabled)return "Avisos deshabilitados en Android. No se realizó ninguna prueba sonora.";
        String a=normal<0?"canal aún no creado":normal==0?"canal bloqueado":
            normal<3?"prioridad baja; sonido no garantizado":
            sound?"tono configurado; reproducción no comprobada":"sin tono configurado";
        String b=silent<0?"canal aún no creado":silent==0?"canal bloqueado":
            silent>=3||silentSound||silentVibrate?"revisar configuración; silencio no garantizado":
            "configuración de baja prioridad sin tono ni vibración";
        return "Avisos normales: "+a+(normal>0?(vibrate?"; vibración configurada":"; sin vibración"):"")+
            "\nDurante conversaciones: "+b+
            "\nSolo configuración local. No confirma sonido real, audífonos, lectura ni voz Spruce.";
    }
}
