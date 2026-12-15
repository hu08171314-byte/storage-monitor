package com.hu08171314.storagepanel;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import java.net.HttpURLConnection;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.net.URL;
import java.util.ArrayList;
import java.util.Enumeration;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * 存储监控台 · 安卓端
 * 连到同一局域网里电脑上运行的服务（默认端口 8770），直接显示同一套面板。
 * 手机端只能看，卸载/扫描等写操作由服务端拒绝（只允许本机执行）。
 */
public class MainActivity extends Activity {

    private static final int PORT = 8770;
    private static final String PREFS = "storage_monitor";
    private static final String KEY_HOST = "host";

    private WebView webView;
    private ProgressBar progress;
    private TextView errorBar;
    private String host;
    private final Handler ui = new Handler(Looper.getMainLooper());

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#070b10"));

        webView = new WebView(this);
        WebSettings s = webView.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        webView.setWebChromeClient(new WebChromeClient());
        webView.setBackgroundColor(Color.parseColor("#070b10"));
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView view, String url) {
                progress.setVisibility(View.GONE);
                errorBar.setVisibility(View.GONE);
            }

            @Override
            public void onReceivedError(WebView view, int errorCode, String description, String failingUrl) {
                progress.setVisibility(View.GONE);
                showError("连不上 " + host + "，确认电脑上的程序开着、手机和电脑在同一个 Wi-Fi");
            }
        });
        root.addView(webView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        progress = new ProgressBar(this);
        FrameLayout.LayoutParams plp = new FrameLayout.LayoutParams(72, 72, Gravity.CENTER);
        root.addView(progress, plp);

        errorBar = new TextView(this);
        errorBar.setTextColor(Color.parseColor("#ff9aa8"));
        errorBar.setTextSize(13f);
        errorBar.setGravity(Gravity.CENTER);
        errorBar.setPadding(28, 20, 28, 20);
        errorBar.setBackgroundColor(Color.parseColor("#33101618"));
        errorBar.setVisibility(View.GONE);
        errorBar.setOnClickListener(v -> askHost(true));
        FrameLayout.LayoutParams elp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM);
        elp.bottomMargin = 48;
        root.addView(errorBar, elp);

        Button gear = new Button(this);
        gear.setText("⚙");
        gear.setTextSize(18f);
        gear.setTextColor(Color.parseColor("#3ee0c0"));
        gear.setBackgroundColor(Color.parseColor("#22000000"));
        gear.setAlpha(0.75f);
        gear.setOnClickListener(v -> askHost(true));
        FrameLayout.LayoutParams glp = new FrameLayout.LayoutParams(120, 120, Gravity.TOP | Gravity.END);
        glp.topMargin = 24;
        glp.rightMargin = 16;
        root.addView(gear, glp);

        setContentView(root);

        SharedPreferences sp = getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        host = sp.getString(KEY_HOST, null);

        if (host == null) {
            askHost(false);
        } else {
            load();
        }
    }

    private void showError(String msg) {
        errorBar.setText(msg + "\n（点这里换个地址）");
        errorBar.setVisibility(View.VISIBLE);
    }

    private void load() {
        progress.setVisibility(View.VISIBLE);
        errorBar.setVisibility(View.GONE);
        webView.loadUrl("http://" + host + ":" + PORT + "/");
    }

    /** 首次进入 / 点齿轮：输电脑 IP，可自动发现 */
    private void askHost(boolean cancelable) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(48, 32, 48, 8);

        TextView tip = new TextView(this);
        tip.setText("电脑 IP（例：192.168.1.5）\n手机需和电脑连同一个 Wi-Fi");
        tip.setTextSize(13f);
        box.addView(tip);

        EditText input = new EditText(this);
        input.setInputType(InputType.TYPE_CLASS_TEXT);
        input.setHint("192.168.1.5");
        if (host != null) input.setText(host);
        box.addView(input);

        Button scan = new Button(this);
        scan.setText("自动发现电脑");
        scan.setOnClickListener(v -> {
            scan.setEnabled(false);
            scan.setText("扫描中…");
            discover(found -> {
                scan.setEnabled(true);
                if (found != null) {
                    input.setText(found);
                    scan.setText("已找到 " + found);
                } else {
                    scan.setText("没找到，手动输一下");
                }
            });
        });
        box.addView(scan);

        AlertDialog.Builder b = new AlertDialog.Builder(this)
                .setTitle("连接电脑")
                .setView(box)
                .setPositiveButton("连接", (d, w) -> {
                    String v = input.getText().toString().trim();
                    if (v.isEmpty()) {
                        Toast.makeText(this, "先填地址", Toast.LENGTH_SHORT).show();
                        return;
                    }
                    host = v;
                    getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY_HOST, v).apply();
                    load();
                });
        if (cancelable) b.setNegativeButton("取消", null);
        AlertDialog dlg = b.create();
        dlg.setCanceledOnTouchOutside(cancelable);
        dlg.show();

        Window w = dlg.getWindow();
        if (w != null) w.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE);
    }

    interface Found { void onFound(String ip); }

    /** 扫本机所在 /24 网段，找开着 8770 的那台电脑 */
    private void discover(Found cb) {
        new Thread(() -> {
            String myIp = localIpv4();
            if (myIp == null) { ui.post(() -> cb.onFound(null)); return; }
            String prefix = myIp.substring(0, myIp.lastIndexOf('.') + 1);
            ExecutorService pool = Executors.newFixedThreadPool(32);
            AtomicBoolean hit = new AtomicBoolean(false);
            List<String> hosts = new ArrayList<>();
            for (int i = 1; i <= 254; i++) hosts.add(prefix + i);

            for (String h : hosts) {
                pool.execute(() -> {
                    if (hit.get()) return;
                    if (probe(h)) {
                        if (hit.compareAndSet(false, true)) ui.post(() -> cb.onFound(h));
                    }
                });
            }
            pool.shutdown();
            new Thread(() -> {
                try { Thread.sleep(15000); } catch (InterruptedException ignored) {}
                if (!hit.get()) ui.post(() -> cb.onFound(null));
            }).start();
        }).start();
    }

    private boolean probe(String ip) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL("http://" + ip + ":" + PORT + "/api/snapshot").openConnection();
            c.setConnectTimeout(400);
            c.setReadTimeout(700);
            c.setRequestMethod("GET");
            return c.getResponseCode() == 200;
        } catch (Exception e) {
            return false;
        } finally {
            if (c != null) c.disconnect();
        }
    }

    private String localIpv4() {
        try {
            Enumeration<NetworkInterface> ifs = NetworkInterface.getNetworkInterfaces();
            while (ifs.hasMoreElements()) {
                NetworkInterface ni = ifs.nextElement();
                if (!ni.isUp() || ni.isLoopback()) continue;
                Enumeration<InetAddress> addrs = ni.getInetAddresses();
                while (addrs.hasMoreElements()) {
                    InetAddress a = addrs.nextElement();
                    if (a instanceof Inet4Address && !a.isLoopbackAddress()) {
                        String ip = a.getHostAddress();
                        if (ip != null && (ip.startsWith("192.168.") || ip.startsWith("10.") || ip.startsWith("172."))) {
                            return ip;
                        }
                    }
                }
            }
        } catch (Exception ignored) {}
        return null;
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }
}
