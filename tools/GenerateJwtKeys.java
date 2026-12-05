import java.nio.file.*;
import java.security.*;
import java.util.Base64;

class GenerateJwtKeys {
    public static void main(String[] args) throws Exception {
        Path dir = Path.of(args[0]);
        Files.createDirectories(dir);
        Path priv = dir.resolve("private-key.pem"), pub = dir.resolve("public-key.pem");
        if (Files.exists(priv) || Files.exists(pub)) {
            if (Files.exists(priv) && Files.exists(pub)) { System.out.println("Existing key files preserved."); return; }
            throw new IllegalStateException("Only one key file exists. Restore its matching pair before continuing.");
        }
        var generator = KeyPairGenerator.getInstance("RSA");
        generator.initialize(2048);
        var pair = generator.generateKeyPair();
        Files.writeString(priv, pem("PRIVATE KEY", pair.getPrivate().getEncoded()), StandardOpenOption.CREATE_NEW);
        Files.writeString(pub, pem("PUBLIC KEY", pair.getPublic().getEncoded()), StandardOpenOption.CREATE_NEW);
        System.out.println("Development signing key pair created.");
    }
    static String pem(String type, byte[] bytes) {
        return "-----BEGIN " + type + "-----\n" + Base64.getMimeEncoder(64, new byte[]{'\n'}).encodeToString(bytes)
                + "\n-----END " + type + "-----\n";
    }
}
