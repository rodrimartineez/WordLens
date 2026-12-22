package com.wordlens.tv;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import org.schabi.newpipe.extractor.NewPipe;
import org.schabi.newpipe.extractor.downloader.Request;
import org.schabi.newpipe.extractor.downloader.Response;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** La web: pregunta si hay que capturar y entrega las frases vistas. */
final class Espikin {
    /** ¿Está pulsado «Capturar»? La consulta sirve además de señal de vida. */
    static boolean capturing() throws Exception {
        return call("GET", "status", null).getBoolean("capture");
    }

    /** Devuelve si la web sigue capturando (deja de hacerlo al gastarse el cupo). */
    static boolean send(String title, List<String> lines) throws Exception {
        JSONObject body = new JSONObject().put("title", title).put("lines", new JSONArray(lines));
        return call("POST", "lines", body).getBoolean("capture");
    }

    private static JSONObject call(String method, String path, JSONObject body)
            throws IOException, JSONException, org.schabi.newpipe.extractor.exceptions.ReCaptchaException {
        Map<String, List<String>> headers = new HashMap<>();
        headers.put("Authorization", Collections.singletonList("Bearer " + BuildConfig.TV_KEY));
        headers.put("Content-Type", Collections.singletonList("application/json"));
        Request request = Request.newBuilder()
                .httpMethod(method)
                .url(BuildConfig.ESPIKIN_URL + "/api/tv/device/" + path)
                .headers(headers)
                .dataToSend(body == null ? null : body.toString().getBytes(StandardCharsets.UTF_8))
                .build();
        Response response = NewPipe.getDownloader().execute(request);
        if (response.responseCode() != 200) throw new IOException("Espikin respondió " + response.responseCode());
        return new JSONObject(response.responseBody());
    }
}
