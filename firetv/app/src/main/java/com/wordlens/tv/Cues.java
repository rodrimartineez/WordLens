package com.wordlens.tv;

import java.util.ArrayList;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Subtítulos VTT -> frases con su momento (mismo criterio que wordlens/capture/firetv.py). */
final class Cues {
    static final class Cue {
        final double start;
        final String text;

        Cue(double start, String text) {
            this.start = start;
            this.text = text;
        }
    }

    private static final int MIN_WORDS = 8;
    private static final int MAX_WORDS = 22;
    private static final Pattern TIMING = Pattern.compile("^(?:(\\d+):)?(\\d\\d):(\\d\\d)\\.(\\d{3}) -->");
    private static final Pattern SENTENCE_END = Pattern.compile("[.!?…]['\"”)]?$");

    /**
     * Las líneas de un VTT. Los subtítulos automáticos repiten la línea anterior en
     * cada bloque: sólo se toma la que es nueva.
     */
    static List<Cue> parseVtt(String vtt) {
        List<Cue> out = new ArrayList<>();
        double start = -1;
        String last = "";
        for (String line : vtt.split("\\r?\\n")) {
            Matcher timing = TIMING.matcher(line);
            if (timing.find()) {
                start = (timing.group(1) == null ? 0 : Integer.parseInt(timing.group(1)) * 3600)
                        + Integer.parseInt(timing.group(2)) * 60
                        + Integer.parseInt(timing.group(3))
                        + Integer.parseInt(timing.group(4)) / 1000.0;
                continue;
            }
            String text = clean(line);
            if (start < 0 || text.isEmpty() || text.equals(last)) continue;
            out.add(new Cue(start, text));
            last = text;
        }
        return out;
    }

    private static String clean(String line) {
        return line.replaceAll("<[^>]*>", "")
                .replaceAll("\\[[^\\]]*\\]", "") // [music], [applause]
                .replace("&nbsp;", " ").replace("&lt;", "<").replace("&gt;", ">")
                .replace("&quot;", "\"").replace("&#39;", "'").replace("&amp;", "&")
                .replaceAll("\\s+", " ").trim();
    }

    /** Une fragmentos cortos en frases con contexto suficiente para traducir. */
    static List<Cue> group(List<Cue> cues) {
        List<Cue> out = new ArrayList<>();
        StringBuilder text = new StringBuilder();
        double start = 0;
        int words = 0;
        for (Cue cue : cues) {
            int count = cue.text.split(" ").length;
            if (words > 0 && words + count > MAX_WORDS) {
                out.add(new Cue(start, text.toString()));
                text.setLength(0);
                words = 0;
            }
            if (words == 0) start = cue.start;
            else text.append(' ');
            text.append(cue.text);
            words += count;
            if (words >= MAX_WORDS || words >= MIN_WORDS && SENTENCE_END.matcher(cue.text).find()) {
                out.add(new Cue(start, text.toString()));
                text.setLength(0);
                words = 0;
            }
        }
        if (words > 0) out.add(new Cue(start, text.toString()));
        return out;
    }

    /**
     * Entrega cada frase cuando la reproducción llega a ella, una sola vez. Lo que
     * se salta hacia delante no se entrega (no se ha visto).
     */
    static final class Follower {
        private static final double LATE_SECONDS = 15;

        private final List<Cue> cues;
        private final boolean[] done;

        Follower(List<Cue> cues) {
            this.cues = cues;
            this.done = new boolean[cues.size()];
        }

        List<String> advance(double position) {
            List<String> out = new ArrayList<>();
            for (int i = 0; i < cues.size() && cues.get(i).start <= position; i++) {
                if (!done[i] && position - cues.get(i).start <= LATE_SECONDS) {
                    done[i] = true;
                    out.add(cues.get(i).text);
                }
            }
            return out;
        }
    }
}
