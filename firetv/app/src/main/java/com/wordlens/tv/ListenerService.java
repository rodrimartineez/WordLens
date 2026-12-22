package com.wordlens.tv;

import android.content.ComponentName;
import android.media.MediaDescription;
import android.media.MediaMetadata;
import android.media.session.MediaController;
import android.media.session.MediaSessionManager;
import android.media.session.PlaybackState;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.SystemClock;
import android.service.notification.NotificationListenerService;
import android.util.Log;

import org.schabi.newpipe.extractor.NewPipe;

import java.util.ArrayList;
import java.util.List;

/**
 * El sistema lo arranca solo al encender el Fire TV. Mientras en Espikin esté pulsado
 * «Capturar», sigue el vídeo de YouTube y envía las frases según se van viendo.
 */
public class ListenerService extends NotificationListenerService {
    private static final String TAG = "WordLensTV";
    private static final String YOUTUBE = "com.amazon.firetv.youtube";
    private static final long POLL_MS = 5000;
    private static final long STATUS_MS = 10_000;
    // Cada envío gasta cupo de IA aunque lleve pocas frases: se juntan.
    private static final int BATCH_LINES = 15;
    private static final int BATCH_CHARS = 3000;
    private static final long BATCH_MS = 40_000;
    private static final long RETRY_MS = 30_000;
    private static final int MAX_LOOKUPS = 3;

    private HandlerThread thread;
    private Handler handler;
    private boolean capture;
    private long statusAt;

    private String video = "";
    private String title = "";
    private Cues.Follower follower;
    private int lookups;
    private long lookupAt;

    private final List<String> buffer = new ArrayList<>();
    private long bufferedSince;
    private long sendAt;

    @Override
    public void onListenerConnected() {
        onListenerDisconnected(); // el sistema puede avisar dos veces: sólo un bucle
        NewPipe.init(new HttpDownloader());
        thread = new HandlerThread("poll");
        thread.start();
        handler = new Handler(thread.getLooper());
        handler.post(this::poll);
        Log.i(TAG, "conectado");
    }

    @Override
    public void onListenerDisconnected() {
        if (thread != null) thread.quitSafely();
    }

    private void poll() {
        try {
            checkStatus();
            if (capture) follow();
        } catch (Exception e) {
            Log.w(TAG, e.toString());
        }
        handler.postDelayed(this::poll, POLL_MS);
    }

    private void checkStatus() throws Exception {
        if (SystemClock.elapsedRealtime() < statusAt) return;
        statusAt = SystemClock.elapsedRealtime() + STATUS_MS;
        setCapture(Espikin.capturing());
    }

    private void setCapture(boolean on) {
        if (on == capture) return;
        capture = on;
        Log.i(TAG, on ? "capturando" : "parado");
        if (!on) { // la próxima sesión empieza de cero
            video = "";
            follower = null;
            buffer.clear();
        }
    }

    private void follow() throws Exception {
        boolean playing = false;
        MediaSessionManager manager = getSystemService(MediaSessionManager.class);
        for (MediaController c : manager.getActiveSessions(new ComponentName(this, ListenerService.class))) {
            if (YOUTUBE.equals(c.getPackageName())) playing = read(c);
        }
        long now = SystemClock.elapsedRealtime();
        // Al pausar o cambiar de vídeo se envía lo que haya, sin esperar a llenar el lote.
        boolean due = !playing || buffer.size() >= BATCH_LINES || now - bufferedSince >= BATCH_MS;
        if (due) send();
    }

    /** Recoge las frases hasta el punto por el que va el vídeo; dice si se está reproduciendo. */
    private boolean read(MediaController c) throws Exception {
        MediaMetadata metadata = c.getMetadata();
        PlaybackState state = c.getPlaybackState();
        if (metadata == null || state == null || state.getState() != PlaybackState.STATE_PLAYING) return false;
        MediaDescription d = metadata.getDescription();
        String newTitle = d.getTitle() == null ? "" : d.getTitle().toString();
        String channel = d.getSubtitle() == null ? "" : d.getSubtitle().toString();
        if (newTitle.isEmpty()) return false;

        String key = newTitle + "\n" + channel;
        if (!key.equals(video)) {
            send(); // las frases del vídeo anterior
            buffer.clear();
            video = key;
            title = newTitle;
            follower = null;
            lookups = 0;
            lookupAt = 0;
        }
        long now = SystemClock.elapsedRealtime();
        if (follower == null) {
            if (lookups >= MAX_LOOKUPS || now < lookupAt) return true;
            lookups++;
            lookupAt = now + RETRY_MS;
            List<Cues.Cue> cues = Captions.lookup(newTitle, channel);
            Log.i(TAG, newTitle + " | " + cues.size() + " frases");
            follower = new Cues.Follower(cues);
        }
        // La posición se calcula después de buscar, que tarda unos segundos.
        double position = (state.getPosition()
                + (SystemClock.elapsedRealtime() - state.getLastPositionUpdateTime())
                * state.getPlaybackSpeed()) / 1000;
        List<String> lines = follower.advance(position);
        if (buffer.isEmpty()) bufferedSince = SystemClock.elapsedRealtime();
        buffer.addAll(lines);
        return true;
    }

    private void send() throws Exception {
        long now = SystemClock.elapsedRealtime();
        if (buffer.isEmpty() || now < sendAt) return;
        int count = 0;
        for (int chars = 0; count < buffer.size() && count < BATCH_LINES; count++) {
            chars += buffer.get(count).length();
            if (chars > BATCH_CHARS && count > 0) break;
        }
        sendAt = now + RETRY_MS; // si falla, se reintenta más tarde con las mismas frases
        boolean on = Espikin.send(title, new ArrayList<>(buffer.subList(0, count)));
        sendAt = 0;
        Log.i(TAG, "enviadas " + count + " frases");
        buffer.subList(0, count).clear();
        bufferedSince = now;
        setCapture(on);
    }
}
