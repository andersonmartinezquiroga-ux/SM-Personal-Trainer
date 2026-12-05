package com.sjm.kairos.mobile;
public final class NoticeSoundStatusSelfTest {
    private static void require(boolean b){if(!b)throw new AssertionError("notice configuration assertion");}
    public static void main(String[] args){
        require(NoticeSoundStatus.describe(false,4,true,true,2,false,false).contains("deshabilitados"));
        require(NoticeSoundStatus.describe(true,-1,false,false,-1,false,false).contains("aún no creado"));
        require(NoticeSoundStatus.describe(true,0,false,false,0,false,false).contains("bloqueado"));
        require(NoticeSoundStatus.describe(true,2,true,false,2,false,false).contains("sonido no garantizado"));
        require(NoticeSoundStatus.describe(true,4,true,true,2,false,false).contains("reproducción no comprobada"));
        require(NoticeSoundStatus.describe(true,4,false,false,2,true,false).contains("silencio no garantizado"));
        require(NoticeSoundStatus.describe(true,4,false,false,2,false,true).contains("silencio no garantizado"));
        require(NoticeSoundStatus.describe(true,4,false,false,4,false,false).contains("silencio no garantizado"));
        require(NoticeSoundStatus.describe(true,4,false,false,2,false,false).contains("No confirma sonido real"));
        System.out.println("NOTICE_SOUND_CONFIGURATION_PASS: 9 checks, no audio playback");
    }
}
