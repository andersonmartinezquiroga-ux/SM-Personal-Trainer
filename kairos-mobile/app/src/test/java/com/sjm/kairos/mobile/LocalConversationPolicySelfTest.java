package com.sjm.kairos.mobile;
public final class LocalConversationPolicySelfTest {
  private static void require(boolean yes){if(!yes)throw new AssertionError("local conversation policy");}
  public static void main(String[] args){
    require(LocalConversationPolicy.answer("¡Hola!",false,false).startsWith("Hola"));
    require(LocalConversationPolicy.answer("Kairós, estado",true,false).contains("requiere verificación"));
    require(LocalConversationPolicy.answer("estado",false,true).contains("pausadas"));
    require(LocalConversationPolicy.answer("¿Qué puedes hacer?",true,false).contains("Aún no ejecuto órdenes"));
    require(LocalConversationPolicy.answer("envía una solicitud",true,false).contains("Aún no tengo"));
    require(LocalConversationPolicy.answer("siga todos",true,false).contains("Aún no tengo"));
    require(LocalConversationPolicy.answer(null,false,false).contains("Aún no tengo"));
    System.out.println("LOCAL_CONVERSATION_POLICY 7/7 PASS");
  }
}
