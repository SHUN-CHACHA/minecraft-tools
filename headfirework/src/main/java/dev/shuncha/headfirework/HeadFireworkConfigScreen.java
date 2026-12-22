package dev.shuncha.headfirework;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.components.AbstractSliderButton;
import net.minecraft.client.gui.components.Button;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.network.chat.Component;

public class HeadFireworkConfigScreen extends Screen {

    private static final float SCALE_MIN = 1.0f;
    private static final float SCALE_MAX = 60.0f;
    private static final int DISPLAY_DURATION_MIN = 1;
    private static final int DISPLAY_DURATION_MAX = 200;
    private static final int FADE_DURATION_MIN = 0;
    private static final int FADE_DURATION_MAX = 100;
    private static final String[] FACING_ORDER = {"north", "east", "south", "west"};
    // 先頭のnullは「強制モードOFF」を表す
    private static final String[] FORCE_FACING_ORDER = {null, "north", "east", "south", "west"};

    // 全体のレイアウト基準(行の高さ・間隔)。ボタンが増えても画面上端が切れないよう詰めてある。
    private static final int ROW_HEIGHT = 20;
    private static final int ROW_GAP = 24;
    private static final int CONTENT_TOP_OFFSET = 110;
    private static final int TITLE_GAP = 20;
    // 画面が小さいときも、題名の上にこれだけは空ける
    private static final int TITLE_MIN_Y = 4;
    // 先頭のFFは不透明の指定。付けないと透明扱いになり、文字が描かれない。
    private static final int TITLE_COLOR = 0xFFFFFFFF;

    private float smallBall;
    private float largeBall;
    private float star;
    private int displayDuration;
    private int fadeDuration;
    private String facing;
    private String forceFacing;

    private Button facingButton;
    private Button forceFacingButton;

    public HeadFireworkConfigScreen() {
        super(Component.literal("HeadFirework 設定"));
        HeadFireworkConfig cfg = HeadFireworkConfig.INSTANCE;
        this.smallBall = cfg.scaleSmallBall;
        this.largeBall = cfg.scaleLargeBall;
        this.star = cfg.scaleStar;
        this.displayDuration = cfg.displayDurationTicks;
        this.fadeDuration = cfg.fadeDurationTicks;
        this.facing = cfg.facing;
        this.forceFacing = cfg.forceFacing;
    }

    // 一番上の行の位置。画面が小さいときは、題名が収まるところまで全体を下げる。
    private int contentTop() {
        return Math.max(TITLE_MIN_Y + TITLE_GAP, this.height / 2 - CONTENT_TOP_OFFSET);
    }

    @Override
    protected void init() {
        int centerX = this.width / 2;
        int sliderX = centerX - 110;
        int resetX = centerX + 95;
        int y = contentTop();

        addScaleRow(sliderX, resetX, y, "小玉", smallBall,
                value -> smallBall = value,
                () -> smallBall = HeadFireworkConfig.DEFAULT_SCALE_SMALL_BALL);
        y += ROW_GAP;

        addScaleRow(sliderX, resetX, y, "大玉", largeBall,
                value -> largeBall = value,
                () -> largeBall = HeadFireworkConfig.DEFAULT_SCALE_LARGE_BALL);
        y += ROW_GAP;

        addScaleRow(sliderX, resetX, y, "星型/バースト", star,
                value -> star = value,
                () -> star = HeadFireworkConfig.DEFAULT_SCALE_STAR);
        y += ROW_GAP;

        addDisplayDurationRow(sliderX, resetX, y);
        y += ROW_GAP;

        addFadeDurationRow(sliderX, resetX, y);
        y += ROW_GAP;

        facingButton = Button.builder(Component.literal(facingLabel()), button -> cycleFacing())
                .bounds(centerX - 100, y, 200, ROW_HEIGHT)
                .build();
        this.addRenderableWidget(facingButton);
        y += ROW_GAP;

        // 強制モード: ONの間は参加者の個人設定(myface)を無視して全員この向きに統一する。
        forceFacingButton = Button.builder(Component.literal(forceFacingLabel()), button -> cycleForceFacing())
                .bounds(centerX - 100, y, 200, ROW_HEIGHT)
                .build();
        this.addRenderableWidget(forceFacingButton);
        y += ROW_GAP;

        this.addRenderableWidget(Button.builder(Component.literal("適用"), button -> applyAndClose())
                .bounds(centerX - 100, y, 95, ROW_HEIGHT)
                .build());
        this.addRenderableWidget(Button.builder(Component.literal("キャンセル"), button -> onClose())
                .bounds(centerX + 5, y, 95, ROW_HEIGHT)
                .build());
    }

    private void addScaleRow(int sliderX, int resetX, int y, String label, float value,
                              java.util.function.Consumer<Float> onChange, Runnable onReset) {
        this.addRenderableWidget(new ScaleSlider(sliderX, y, 180, 20, label, value, onChange));
        this.addRenderableWidget(Button.builder(Component.literal("R"), button -> {
                    onReset.run();
                    this.clearWidgets();
                    this.init();
                })
                .bounds(resetX, y, 20, 20)
                .build());
    }

    private void addDisplayDurationRow(int sliderX, int resetX, int y) {
        this.addRenderableWidget(new IntSlider(sliderX, y, 180, 20, "表示時間(tick)",
                displayDuration, DISPLAY_DURATION_MIN, DISPLAY_DURATION_MAX,
                value -> displayDuration = value));
        this.addRenderableWidget(Button.builder(Component.literal("R"), button -> {
                    displayDuration = HeadFireworkConfig.DEFAULT_DISPLAY_DURATION_TICKS;
                    this.clearWidgets();
                    this.init();
                })
                .bounds(resetX, y, 20, 20)
                .build());
    }

    private void addFadeDurationRow(int sliderX, int resetX, int y) {
        this.addRenderableWidget(new IntSlider(sliderX, y, 180, 20, "フェードアウト時間(tick)",
                fadeDuration, FADE_DURATION_MIN, FADE_DURATION_MAX,
                value -> fadeDuration = value));
        this.addRenderableWidget(Button.builder(Component.literal("R"), button -> {
                    fadeDuration = HeadFireworkConfig.DEFAULT_FADE_DURATION_TICKS;
                    this.clearWidgets();
                    this.init();
                })
                .bounds(resetX, y, 20, 20)
                .build());
    }

    private String facingLabel() {
        String jp = switch (facing) {
            case "north" -> "北";
            case "east" -> "東";
            case "west" -> "西";
            default -> "南";
        };
        return "顔の向き: " + jp + " (" + facing + ")";
    }

    private void cycleFacing() {
        int currentIndex = 0;
        for (int i = 0; i < FACING_ORDER.length; i++) {
            if (FACING_ORDER[i].equals(facing)) {
                currentIndex = i;
                break;
            }
        }
        facing = FACING_ORDER[(currentIndex + 1) % FACING_ORDER.length];
        if (facingButton != null) {
            facingButton.setMessage(Component.literal(facingLabel()));
        }
    }

    private String forceFacingLabel() {
        if (forceFacing == null) {
            return "強制モード: OFF(個人設定を優先)";
        }
        String jp = switch (forceFacing) {
            case "north" -> "北";
            case "east" -> "東";
            case "west" -> "西";
            default -> "南";
        };
        return "強制モード: " + jp + " (" + forceFacing + ") に統一";
    }

    private void cycleForceFacing() {
        int currentIndex = 0;
        for (int i = 0; i < FORCE_FACING_ORDER.length; i++) {
            if (java.util.Objects.equals(FORCE_FACING_ORDER[i], forceFacing)) {
                currentIndex = i;
                break;
            }
        }
        forceFacing = FORCE_FACING_ORDER[(currentIndex + 1) % FORCE_FACING_ORDER.length];
        if (forceFacingButton != null) {
            forceFacingButton.setMessage(Component.literal(forceFacingLabel()));
        }
    }

    private void applyAndClose() {
        sendConfigCommand("small_ball", smallBall);
        sendConfigCommand("large_ball", largeBall);
        sendConfigCommand("star", star);
        sendConfigCommand("creeper", star);
        sendConfigCommand("burst", star);
        sendIntCommand("display_duration", displayDuration);
        sendIntCommand("fade_duration", fadeDuration);
        sendFacingCommand(facing);
        sendForceFacingCommand(forceFacing);
        onClose();
    }

    private void sendConfigCommand(String shape, float value) {
        Minecraft client = Minecraft.getInstance();
        if (client.player != null) {
            String command = "headfirework config scale " + shape + " " + value;
            client.player.connection.sendCommand(command);
        }
    }

    private void sendIntCommand(String key, int value) {
        Minecraft client = Minecraft.getInstance();
        if (client.player != null) {
            String command = "headfirework config " + key + " " + value;
            client.player.connection.sendCommand(command);
        }
    }

    private void sendFacingCommand(String direction) {
        Minecraft client = Minecraft.getInstance();
        if (client.player != null) {
            String command = "headfirework config facing " + direction;
            client.player.connection.sendCommand(command);
        }
    }

    private void sendForceFacingCommand(String direction) {
        Minecraft client = Minecraft.getInstance();
        if (client.player != null) {
            String command = "headfirework config force_facing " + (direction != null ? direction : "off");
            client.player.connection.sendCommand(command);
        }
    }

    @Override
    public void extractRenderState(GuiGraphicsExtractor extractor, int mouseX, int mouseY, float partialTick) {
        super.extractRenderState(extractor, mouseX, mouseY, partialTick);
        extractor.centeredText(this.font, this.title, this.width / 2, contentTop() - TITLE_GAP, TITLE_COLOR);
    }

    @Override
    public boolean isPauseScreen() {
        return false;
    }

    private static class ScaleSlider extends AbstractSliderButton {
        private final String label;
        private final java.util.function.Consumer<Float> onChange;

        ScaleSlider(int x, int y, int width, int height, String label, float initialValue,
                    java.util.function.Consumer<Float> onChange) {
            super(x, y, width, height, Component.literal(label + ": " + String.format("%.1f", initialValue)),
                    (initialValue - SCALE_MIN) / (SCALE_MAX - SCALE_MIN));
            this.label = label;
            this.onChange = onChange;
        }

        @Override
        protected void updateMessage() {
            float value = SCALE_MIN + (float) this.value * (SCALE_MAX - SCALE_MIN);
            this.setMessage(Component.literal(label + ": " + String.format("%.1f", value)));
        }

        @Override
        protected void applyValue() {
            float value = SCALE_MIN + (float) this.value * (SCALE_MAX - SCALE_MIN);
            onChange.accept(value);
        }
    }

    private static class IntSlider extends AbstractSliderButton {
        private final String label;
        private final int min;
        private final int max;
        private final java.util.function.Consumer<Integer> onChange;

        IntSlider(int x, int y, int width, int height, String label, int initialValue, int min, int max,
                   java.util.function.Consumer<Integer> onChange) {
            super(x, y, width, height, Component.literal(label + ": " + initialValue),
                    (double) (initialValue - min) / (max - min));
            this.label = label;
            this.min = min;
            this.max = max;
            this.onChange = onChange;
        }

        @Override
        protected void updateMessage() {
            int intValue = min + (int) Math.round(this.value * (max - min));
            this.setMessage(Component.literal(label + ": " + intValue));
        }

        @Override
        protected void applyValue() {
            int intValue = min + (int) Math.round(this.value * (max - min));
            onChange.accept(intValue);
        }
    }
}
