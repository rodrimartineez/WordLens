package com.wordlens.tv;

import static org.junit.Assert.assertEquals;

import org.junit.Test;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;

public class CuesTest {
    private static final String AUTO = "WEBVTT\nKind: captions\nLanguage: en\n\n"
            + "00:00:00.654 --> 00:00:13.770 align:start position:0%\n \n[music]\n\n"
            + "00:00:13.770 --> 00:00:15.690 align:start position:0%\n \nso<00:00:14.000><c> today</c>\n\n"
            + "00:00:15.690 --> 00:00:15.700 align:start position:0%\nso today\n \n\n"
            + "00:00:15.700 --> 00:00:18.000 align:start position:0%\nso today\nwe&#39;re<00:00:16.000><c> baking</c>\n";

    @Test
    public void automaticCaptionsDoNotRepeatLines() {
        List<Cues.Cue> cues = Cues.parseVtt(AUTO);
        assertEquals(2, cues.size());
        assertEquals("so today", cues.get(0).text);
        assertEquals("we're baking", cues.get(1).text);
        assertEquals(15.7, cues.get(1).start, 0.001);
    }

    @Test
    public void shortFragmentsBecomeSentences() {
        List<Cues.Cue> cues = Cues.group(Arrays.asList(
                new Cues.Cue(1, "So in college, I was"),
                new Cues.Cue(3, "a government major, which means a lot."),
                new Cues.Cue(6, "Right.")));
        assertEquals(2, cues.size());
        assertEquals("So in college, I was a government major, which means a lot.", cues.get(0).text);
        assertEquals("Right.", cues.get(1).text);
    }

    @Test
    public void followerGivesEachSentenceOnceAndSkipsWhatWasNotSeen() {
        Cues.Follower follower = new Cues.Follower(Arrays.asList(
                new Cues.Cue(1, "a"), new Cues.Cue(30, "b"), new Cues.Cue(100, "c")));
        assertEquals(Collections.singletonList("a"), follower.advance(2));
        assertEquals(Collections.emptyList(), follower.advance(3));
        assertEquals(Collections.singletonList("c"), follower.advance(101));
        assertEquals(Collections.emptyList(), follower.advance(32 - 30));
    }
}
