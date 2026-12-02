package com.sjm.kairos.readback;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** Credential is entered by the device owner once. Never baked into APK. */
final class SecureDeviceToken {
  private static final String KEY_ALIAS="SJM_KAIROS_V3_READBACK_ONLY";
  private static final String PREFS="sjm_pairing_v3";
  private static final String ENTRY="encrypted_token";
  private SecureDeviceToken(){}

  static synchronized void save(Context context,String value) throws Exception {
    if(value==null || !value.matches("[a-f0-9]{64}"))
      throw new IllegalArgumentException("Expected 64 lowercase hexadecimal characters");
    Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");
    cipher.init(Cipher.ENCRYPT_MODE,key());
    byte[] cipherText=cipher.doFinal(value.getBytes(StandardCharsets.US_ASCII));
    String encoded=Base64.encodeToString(cipher.getIV(),Base64.NO_WRAP)+"."+
      Base64.encodeToString(cipherText,Base64.NO_WRAP);
    context.getSharedPreferences(PREFS,Context.MODE_PRIVATE).edit().putString(ENTRY,encoded).apply();
  }
  static synchronized String load(Context context) {
    String encoded=context.getSharedPreferences(PREFS,Context.MODE_PRIVATE)
      .getString(ENTRY,"");
    if(encoded.isEmpty())return null;
    try{
      String[] parts=encoded.split("\\.",2);
      if(parts.length!=2)return null;
      byte[] iv=Base64.decode(parts[0],Base64.NO_WRAP);
      byte[] cipherText=Base64.decode(parts[1],Base64.NO_WRAP);
      Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");
      cipher.init(Cipher.DECRYPT_MODE,key(),new GCMParameterSpec(128,iv));
      String v=new String(cipher.doFinal(cipherText),StandardCharsets.US_ASCII);
      return v.matches("[a-f0-9]{64}")?v:null;
    }catch(Exception ignored){return null;}
  }
  static void forget(Context context) {
    context.getSharedPreferences(PREFS,Context.MODE_PRIVATE).edit().remove(ENTRY).apply();
  }
  private static SecretKey key() throws Exception {
    KeyStore ks=KeyStore.getInstance("AndroidKeyStore");ks.load(null);
    if(!ks.containsAlias(KEY_ALIAS)){
      KeyGenerator gen=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore");
      gen.init(new KeyGenParameterSpec.Builder(KEY_ALIAS,
        KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT)
        .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
        .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
        .setKeySize(256).build());
      gen.generateKey();
    }
    return ((KeyStore.SecretKeyEntry)ks.getEntry(KEY_ALIAS,null)).getSecretKey();
  }
}
