package dev.shuncha.headfirework;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.server.level.ServerPlayer;

import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * サーバー側で作る文(コマンドの返事・花火の名前)をまとめるクラス。
 * 文は言語ファイル(assets/headfirework/lang)のキーで送るので、見る人のゲームの言語で表示される。
 * このMODを入れていない人はキーを訳せないため、代わりに表示する文(fallback)も必ず付ける。
 */
public final class HeadFireworkText {

    private static final Map<String, String> JAPANESE = load("ja_jp");
    private static final Map<String, String> ENGLISH = load("en_us");
    /** 花火の名前のキーは、人数ごとに1〜4まである。 */
    private static final int MAX_NAMES = 4;

    private HeadFireworkText() {
    }

    /** コマンドの返事。fallbackは実行した人の言語に合わせる(プレイヤー以外は日本語)。 */
    public static MutableComponent reply(CommandSourceStack source, String key, Object... args) {
        boolean japanese = !(source.getEntity() instanceof ServerPlayer player)
                || player.clientInformation().language().toLowerCase(Locale.ROOT).startsWith("ja");
        String fullKey = "command.headfirework." + key;
        return Component.translatableWithFallback(fullKey, (japanese ? JAPANESE : ENGLISH).get(fullKey), args);
    }

    /**
     * 花火の名前。作った人の言語でデータが変わると同じ花火が重ならなくなるので、fallbackは常に日本語にする。
     *
     * @param names 頭の持ち主の名前(StringまたはComponent)。重複は除いておくこと
     */
    public static MutableComponent fireworkName(List<?> names) {
        Object[] args = names.toArray();
        if (args.length > MAX_NAMES) {
            StringBuilder joined = new StringBuilder();
            for (Object name : args) {
                joined.append(joined.isEmpty() ? "" : "・")
                        .append(name instanceof Component component ? component.getString() : name);
            }
            args = new Object[]{joined.toString()};
        }
        return item("firework." + args.length, args);
    }

    /** 頭の持ち主の名前。名前がないときは「プレイヤー(名称不明)」。 */
    public static Object ownerName(String playerName) {
        return playerName == null || playerName.isEmpty() ? item("unknown_player") : playerName;
    }

    private static MutableComponent item(String key, Object... args) {
        String fullKey = "item.headfirework." + key;
        return Component.translatableWithFallback(fullKey, JAPANESE.get(fullKey), args);
    }

    private static Map<String, String> load(String language) {
        Map<String, String> texts = new HashMap<>();
        String path = "/assets/headfirework/lang/" + language + ".json";
        try (InputStream in = HeadFireworkText.class.getResourceAsStream(path)) {
            if (in == null) {
                throw new IOException("not found");
            }
            JsonObject json = JsonParser.parseReader(new InputStreamReader(in, StandardCharsets.UTF_8)).getAsJsonObject();
            for (Map.Entry<String, JsonElement> entry : json.entrySet()) {
                texts.put(entry.getKey(), entry.getValue().getAsString());
            }
        } catch (IOException | RuntimeException e) {
            HeadFireworkMod.LOGGER.warn("HeadFirework: failed to load {}", path, e);
        }
        return texts;
    }
}
