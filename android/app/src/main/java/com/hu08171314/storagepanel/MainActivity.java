package com.hu08171314.storagepanel;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.AlertDialog;
import android.app.AppOpsManager;
import android.app.usage.StorageStats;
import android.app.usage.StorageStatsManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.drawable.Drawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.os.Process;
import android.os.StatFs;
import android.os.UserHandle;
import android.os.storage.StorageManager;
import android.provider.Settings;
import android.text.InputType;
import android.util.Base64;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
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

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.net.HttpURLConnection;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.net.URL;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * 存储监控台 · 安卓端
 *
 * 默认是本机模式：看运行内存 / 存储 / 每个 App 的占用，选中后可批量卸载
 * （免 root，卸载时每个应用由系统弹确认框）。
 * 也能一键切到「连电脑」模式，看同一 Wi-Fi 下电脑上的面板（只读）。
 */
public class MainActivity extends Activity {

    private static final int PORT = 8770;
    private static final int REQ_UNINSTALL = 1001;
    private static final String PREFS = "storage_monitor";
    private static final String KEY_HOST = "host";
    private static final String LOCAL_URL = "file:///android_asset/index.html";

    private WebView webView;
    private ProgressBar progress;
    private TextView errorBar;
    private Button homeBtn;

    private String host;
    private boolean remoteMode = false;

    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ArrayDeque<String> queue = new ArrayDeque<>();
    private String currentPkg;
    private int totalCount = 0, okCount = 0, failCount = 0;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#070b10"));

        webView = new WebView(this);
        WebSettings s = webView.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setSupportZoom(false);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        webView.setBackgroundColor(Color.parseColor("#070b10"));
        webView.addJavascriptInterface(new Bridge(), "Native");
        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onJsAlert(WebView v, String url, String msg, final android.webkit.JsResult r) {
                new AlertDialog.Builder(MainActivity.this).setMessage(msg)
                        .setPositiveButton("知道了", (d, w) -> r.confirm()).setCancelable(false).show();
                return true;
            }

            @Override
            public boolean onJsConfirm(WebView v, String url, String msg, final android.webkit.JsResult r) {
                new AlertDialog.Builder(MainActivity.this).setMessage(msg)
                        .setPositiveButton("确定", (d, w) -> r.confirm())
                        .setNegativeButton("取消", (d, w) -> r.cancel()).show();
                return true;
            }
        });
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView view, String url) {
                progress.setVisibility(View.GONE);
            }

            @Override
            public void onReceivedError(WebView view, int errorCode, String description, String failingUrl) {
                progress.setVisibility(View.GONE);
                if (remoteMode) {
                    errorBar.setVisibility(View.VISIBLE);
                    errorBar.setText("连不上 " + host + "，确认电脑上的程序开着、手机和电脑在同一个 Wi-Fi\n（点这里换个地址）");
                }
            }
        });
        root.addView(webView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        progress = new ProgressBar(this);
        progress.setVisibility(View.GONE);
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

        // 只在「连电脑」模式出现的返回按钮
        homeBtn = new Button(this);
        homeBtn.setText("本机");
        homeBtn.setTextSize(12f);
        homeBtn.setTextColor(Color.parseColor("#3ee0c0"));
        homeBtn.setBackgroundColor(Color.parseColor("#22000000"));
        homeBtn.setAlpha(0.85f);
        homeBtn.setVisibility(View.GONE);
        homeBtn.setOnClickListener(v -> loadLocal());
        FrameLayout.LayoutParams hlp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, 108, Gravity.TOP | Gravity.END);
        hlp.topMargin = 16;
        hlp.rightMargin = 12;
        root.addView(homeBtn, hlp);

        setContentView(root);

        SharedPreferences sp = getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        host = sp.getString(KEY_HOST, null);

        loadLocal();
    }

    /* ---------------------------------- 模式切换 ---------------------------------- */

    private void loadLocal() {
        remoteMode = false;
        homeBtn.setVisibility(View.GONE);
        errorBar.setVisibility(View.GONE);
        progress.setVisibility(View.GONE);
        webView.loadUrl(LOCAL_URL);
    }

    private void loadRemote() {
        if (host == null || host.trim().isEmpty()) {
            askHost(false);
            return;
        }
        remoteMode = true;
        homeBtn.setVisibility(View.VISIBLE);
        errorBar.setVisibility(View.GONE);
        progress.setVisibility(View.VISIBLE);
        webView.loadUrl("http://" + host + ":" + PORT + "/");
    }

    /** 输电脑 IP，可自动发现 */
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
                .setTitle("连接电脑面板")
                .setView(box)
                .setPositiveButton("连接", (d, w) -> {
                    String v = input.getText().toString().trim();
                    if (v.isEmpty()) {
                        Toast.makeText(this, "先填地址", Toast.LENGTH_SHORT).show();
                        return;
                    }
                    host = v;
                    getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY_HOST, v).apply();
                    loadRemote();
                });
        if (cancelable) b.setNegativeButton("取消", null);
        AlertDialog dlg = b.create();
        dlg.setCanceledOnTouchOutside(cancelable);
        dlg.show();

        Window w = dlg.getWindow();
        if (w != null) w.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE);
    }

    interface Found {
        void onFound(String ip);
    }

    private void discover(Found cb) {
        new Thread(() -> {
            String myIp = localIpv4();
            if (myIp == null) {
                ui.post(() -> cb.onFound(null));
                return;
            }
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
                try {
                    Thread.sleep(15000);
                } catch (InterruptedException ignored) {
                }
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
            java.util.Enumeration<NetworkInterface> ifs = NetworkInterface.getNetworkInterfaces();
            while (ifs.hasMoreElements()) {
                NetworkInterface ni = ifs.nextElement();
                if (!ni.isUp() || ni.isLoopback()) continue;
                java.util.Enumeration<InetAddress> addrs = ni.getInetAddresses();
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
        } catch (Exception ignored) {
        }
        return null;
    }

    /* ------------------------------- 本机数据 / 卸载 ------------------------------- */

    private void js(String code) {
        ui.post(() -> {
            if (webView != null) webView.evaluateJavascript(code, null);
        });
    }

    private boolean hasUsageAccess() {
        try {
            AppOpsManager ops = (AppOpsManager) getSystemService(Context.APP_OPS_SERVICE);
            int mode;
            if (Build.VERSION.SDK_INT >= 29) {
                mode = ops.unsafeCheckOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), getPackageName());
            } else {
                mode = ops.checkOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), getPackageName());
            }
            return mode == AppOpsManager.MODE_ALLOWED;
        } catch (Exception e) {
            return false;
        }
    }

    private String deviceInfoJson() {
        JSONObject o = new JSONObject();
        try {
            ActivityManager am = (ActivityManager) getSystemService(Context.ACTIVITY_SERVICE);
            ActivityManager.MemoryInfo mi = new ActivityManager.MemoryInfo();
            if (am != null) am.getMemoryInfo(mi);

            StatFs sf = new StatFs(Environment.getDataDirectory().getPath());

            o.put("model", Build.MANUFACTURER + " " + Build.MODEL);
            o.put("android", "Android " + Build.VERSION.RELEASE);
            o.put("sdk", Build.VERSION.SDK_INT);
            o.put("ramTotal", mi.totalMem);
            o.put("ramAvail", mi.availMem);
            o.put("storageTotal", sf.getTotalBytes());
            o.put("storageFree", sf.getAvailableBytes());
            o.put("hasUsage", hasUsageAccess());
            o.put("canSize", Build.VERSION.SDK_INT >= 26);
        } catch (Exception e) {
            // 尽力而为
        }
        return o.toString();
    }

    private long packageSizeBytes(String pkg) {
        if (Build.VERSION.SDK_INT < 26) return -1;
        try {
            StorageStatsManager ssm = (StorageStatsManager) getSystemService(Context.STORAGE_STATS_SERVICE);
            StorageManager sm = (StorageManager) getSystemService(Context.STORAGE_SERVICE);
            if (ssm == null || sm == null) return -1;
            UUID uuid = sm.getUuidForPath(Environment.getDataDirectory());
            StorageStats st = ssm.queryStatsForPackage(uuid, pkg, UserHandle.getUserHandleForUid(Process.myUid()));
            return st.getAppBytes() + st.getDataBytes() + st.getCacheBytes();
        } catch (Exception e) {
            return -1;
        }
    }

    private String iconBase64(PackageManager pm, ApplicationInfo ai) {
        try {
            Drawable d = pm.getApplicationIcon(ai);
            int px = 48;
            Bitmap bm = Bitmap.createBitmap(px, px, Bitmap.Config.ARGB_8888);
            Canvas c = new Canvas(bm);
            d.setBounds(0, 0, px, px);
            d.draw(c);
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            bm.compress(Bitmap.CompressFormat.PNG, 85, bos);
            bm.recycle();
            return "data:image/png;base64," + Base64.encodeToString(bos.toByteArray(), Base64.NO_WRAP);
        } catch (Exception e) {
            return "";
        }
    }

    private void loadAppsAsync() {
        new Thread(() -> {
            final PackageManager pm = getPackageManager();
            List<JSONObject> rows = new ArrayList<>();
            List<ApplicationInfo> apps = pm.getInstalledApplications(PackageManager.GET_META_DATA);
            for (ApplicationInfo ai : apps) {
                try {
                    boolean system = (ai.flags & ApplicationInfo.FLAG_SYSTEM) != 0
                            && (ai.flags & ApplicationInfo.FLAG_UPDATED_SYSTEM_APP) == 0;
                    boolean hasLauncher = pm.getLaunchIntentForPackage(ai.packageName) != null;
                    if (system && !hasLauncher) continue;

                    JSONObject o = new JSONObject();
                    o.put("pkg", ai.packageName);
                    o.put("label", String.valueOf(pm.getApplicationLabel(ai)));
                    o.put("size", packageSizeBytes(ai.packageName));
                    o.put("system", system);
                    o.put("icon", iconBase64(pm, ai));
                    rows.add(o);
                } catch (Exception ignored) {
                }
            }

            rows.sort((a, b) -> {
                long sa = a.optLong("size", -1), sb = b.optLong("size", -1);
                if (sa != sb) return Long.compare(sb, sa);
                return a.optString("label").compareToIgnoreCase(b.optString("label"));
            });

            js("App.onAppsStart(" + rows.size() + ")");
            int chunk = 12;
            for (int i = 0; i < rows.size(); i += chunk) {
                JSONArray part = new JSONArray();
                for (int k = i; k < Math.min(i + chunk, rows.size()); k++) part.put(rows.get(k));
                js("App.onAppsChunk(" + part.toString() + ")");
                try {
                    Thread.sleep(30);
                } catch (InterruptedException ignored) {
                }
            }
            js("App.onAppsEnd()");
        }).start();
    }

    private void startUninstall(List<String> pkgs) {
        queue.clear();
        queue.addAll(pkgs);
        totalCount = pkgs.size();
        okCount = 0;
        failCount = 0;
        js("App.onUninstallStart(" + totalCount + ")");
        nextUninstall();
    }

    private void nextUninstall() {
        ui.post(() -> {
            String pkg = queue.poll();
            if (pkg == null) {
                int ok = okCount, fail = failCount;
                js("App.onUninstallDone(" + ok + "," + fail + ")");
                return;
            }
            currentPkg = pkg;
            try {
                Intent i = new Intent(Intent.ACTION_DELETE, Uri.parse("package:" + pkg));
                i.putExtra(Intent.EXTRA_RETURN_RESULT, true);
                startActivityForResult(i, REQ_UNINSTALL);
            } catch (Exception e) {
                failCount++;
                js("App.onUninstallProgress(" + JSONObject.quote(pkg) + ",false)");
                nextUninstall();
            }
        });
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_UNINSTALL) {
            boolean ok = resultCode == RESULT_OK;
            if (ok) okCount++;
            else failCount++;
            js("App.onUninstallProgress(" + JSONObject.quote(currentPkg == null ? "" : currentPkg) + "," + ok + ")");
            nextUninstall();
        }
    }

    /* ---------------------------------- JS 桥 ---------------------------------- */

    public class Bridge {
        @JavascriptInterface
        public String deviceInfo() {
            return deviceInfoJson();
        }

        @JavascriptInterface
        public void loadApps() {
            loadAppsAsync();
        }

        @JavascriptInterface
        public void openUsageSettings() {
            ui.post(() -> {
                try {
                    startActivity(new Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS));
                } catch (Exception e) {
                    Toast.makeText(MainActivity.this, "打不开设置页，手动去：设置 → 应用 → 特殊权限 → 使用情况访问",
                            Toast.LENGTH_LONG).show();
                }
            });
        }

        @JavascriptInterface
        public void askUninstall(String pkgsJson) {
            final List<String> pkgs = new ArrayList<>();
            try {
                JSONArray arr = new JSONArray(pkgsJson);
                for (int i = 0; i < arr.length(); i++) pkgs.add(arr.getString(i));
            } catch (Exception ignored) {
            }
            if (pkgs.isEmpty()) return;
            ui.post(() -> new AlertDialog.Builder(MainActivity.this)
                    .setTitle("卸载 " + pkgs.size() + " 个应用")
                    .setMessage("免 root 卸载时，系统会对每个应用弹一次确认框，一个个点「确定」即可。\n"
                            + "想中途停下就点取消，已处理的不会回滚。")
                    .setPositiveButton("开始", (d, w) -> startUninstall(pkgs))
                    .setNegativeButton("取消", null)
                    .show());
        }

        @JavascriptInterface
        public void openRemote() {
            ui.post(() -> askHost(true));
        }

        @JavascriptInterface
        public void openLocal() {
            ui.post(MainActivity.this::loadLocal);
        }

        @JavascriptInterface
        public void toast(String msg) {
            ui.post(() -> Toast.makeText(MainActivity.this, msg, Toast.LENGTH_SHORT).show());
        }
    }

    @Override
    public void onBackPressed() {
        if (remoteMode) {
            loadLocal();
            return;
        }
        if (webView != null && webView.canGoBack() && !LOCAL_URL.equals(webView.getUrl())) {
            webView.goBack();
            return;
        }
        super.onBackPressed();
    }
}
