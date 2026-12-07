package com.sjm.kairos.mobile;

import java.text.Normalizer;
import java.util.Locale;

/** Only informational local commands. No external side effects or arbitrary execution. */
final class LocalConversationPolicy {
    private LocalConversationPolicy(){}
    static String answer(String raw, boolean linked, boolean paused){
        String s=Normalizer.normalize(raw==null?"":raw,Normalizer.Form.NFD)
            .replaceAll("\\p{M}","").toLowerCase(Locale.ROOT)
            .replaceAll("[^a-z0-9 ]"," ").trim().replaceAll("\\s+"," ");
        if(s.startsWith("kairos "))s=s.substring(7);
        switch(s){
            case "hola": case "buenos dias": case "buenas tardes": case "buenas noches":
                return "Hola. Soy Kairós. Estoy listo para las consultas locales.";
            case "estado": case "como estas": case "estado del sistema": case "estas conectado":
                return (linked?"Tengo una vinculación local guardada. La conexión remota requiere verificación.":"No tengo una vinculación local guardada.")
                    +(paused?" Las órdenes remotas están pausadas.":" La recepción de órdenes remotas está habilitada localmente.");
            case "ayuda": case "que puedes hacer": case "que sabes hacer":
                return "Puedo escuchar consultas locales y responder en español. Pregúntame por el estado o di hola. Aún no ejecuto órdenes por dictado.";
            case "gracias": return "Con mucho gusto.";
            default: return "He recibido tu frase. Aún no tengo una respuesta local para esa consulta.";
        }
    }
}
