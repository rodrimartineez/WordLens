package com.wordlens.tv;

import org.schabi.newpipe.extractor.downloader.Downloader;
import org.schabi.newpipe.extractor.downloader.Request;
import org.schabi.newpipe.extractor.downloader.Response;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;

/** El cliente HTTP que NewPipeExtractor pide a la app que lo usa. */
final class HttpDownloader extends Downloader {
    private static final String USER_AGENT =
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0";

    @Override
    public Response execute(Request request) throws IOException {
        HttpURLConnection conn = (HttpURLConnection) new URL(request.url()).openConnection();
        conn.setConnectTimeout(15000);
        conn.setReadTimeout(20000);
        conn.setRequestMethod(request.httpMethod());
        conn.setRequestProperty("User-Agent", USER_AGENT);
        for (Map.Entry<String, List<String>> header : request.headers().entrySet()) {
            conn.setRequestProperty(header.getKey(), String.join("; ", header.getValue()));
        }
        byte[] data = request.dataToSend();
        if (data != null) {
            conn.setDoOutput(true);
            try (OutputStream out = conn.getOutputStream()) {
                out.write(data);
            }
        }
        int code = conn.getResponseCode();
        ByteArrayOutputStream body = new ByteArrayOutputStream();
        try (InputStream in = code >= 400 ? conn.getErrorStream() : conn.getInputStream()) {
            if (in != null) {
                byte[] buffer = new byte[8192];
                for (int n; (n = in.read(buffer)) != -1; ) body.write(buffer, 0, n);
            }
        }
        return new Response(code, conn.getResponseMessage(), conn.getHeaderFields(),
                new String(body.toByteArray(), StandardCharsets.UTF_8), conn.getURL().toString());
    }
}
