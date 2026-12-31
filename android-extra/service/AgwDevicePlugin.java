package in.agwgroup.service;

import android.Manifest;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.location.LocationManager;
import android.net.Uri;
import android.os.Build;
import android.os.PowerManager;
import android.provider.Settings;
import androidx.core.app.ActivityCompat;
import androidx.core.app.NotificationManagerCompat;
import androidx.core.content.ContextCompat;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/* AGW Service (31 Dec 2026, Pavas): the same phone checks as AGW Receipts, plus openUrl, which hands a file link
   (drawings, bills, handover forms) to the phone's own viewer because intent:// links do not work inside the app. */
@CapacitorPlugin(name = "AgwDevice")
public class AgwDevicePlugin extends Plugin {
  private boolean granted(String p) {
    return ContextCompat.checkSelfPermission(getContext(), p) == PackageManager.PERMISSION_GRANTED;
  }

  @PluginMethod
  public void status(PluginCall call) {
    Context c = getContext();
    JSObject r = new JSObject();
    boolean fine = granted(Manifest.permission.ACCESS_FINE_LOCATION);
    boolean bg = Build.VERSION.SDK_INT < 29 ? fine : granted(Manifest.permission.ACCESS_BACKGROUND_LOCATION);
    LocationManager lm = (LocationManager) c.getSystemService(Context.LOCATION_SERVICE);
    boolean gpsOn = lm != null && (Build.VERSION.SDK_INT >= 28 ? lm.isLocationEnabled() : lm.isProviderEnabled(LocationManager.GPS_PROVIDER));
    boolean notif = NotificationManagerCompat.from(c).areNotificationsEnabled();
    PowerManager pm = (PowerManager) c.getSystemService(Context.POWER_SERVICE);
    boolean batt = Build.VERSION.SDK_INT < 23 || (pm != null && pm.isIgnoringBatteryOptimizations(c.getPackageName()));
    r.put("location", fine);
    r.put("always", bg);
    r.put("gps", gpsOn);
    r.put("notifications", notif);
    r.put("battery", batt);
    r.put("sdk", Build.VERSION.SDK_INT);
    r.put("version", 4);
    call.resolve(r);
  }

  @PluginMethod
  public void askLocation(PluginCall call) {
    if (!granted(Manifest.permission.ACCESS_FINE_LOCATION)) {
      ActivityCompat.requestPermissions(getActivity(), new String[]{Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION}, 7101);
    } else if (Build.VERSION.SDK_INT >= 29 && !granted(Manifest.permission.ACCESS_BACKGROUND_LOCATION)) {
      if (Build.VERSION.SDK_INT >= 30) { openApp(); } // Android 11+: "Allow all the time" only from the app's settings page
      else ActivityCompat.requestPermissions(getActivity(), new String[]{Manifest.permission.ACCESS_BACKGROUND_LOCATION}, 7102);
    }
    call.resolve();
  }

  @PluginMethod
  public void askNotifications(PluginCall call) {
    if (Build.VERSION.SDK_INT >= 33 && !granted(Manifest.permission.POST_NOTIFICATIONS)) {
      ActivityCompat.requestPermissions(getActivity(), new String[]{Manifest.permission.POST_NOTIFICATIONS}, 7103);
    } else {
      Intent i = new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS);
      i.putExtra(Settings.EXTRA_APP_PACKAGE, getContext().getPackageName());
      i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
      try { getContext().startActivity(i); } catch (Exception e) { openApp(); }
    }
    call.resolve();
  }

  @PluginMethod
  public void askBattery(PluginCall call) {
    try {
      Intent i = new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS);
      i.setData(Uri.parse("package:" + getContext().getPackageName()));
      i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
      getContext().startActivity(i);
    } catch (Exception e) {
      try {
        Intent j = new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS);
        j.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        getContext().startActivity(j);
      } catch (Exception e2) { openApp(); }
    }
    call.resolve();
  }

  @PluginMethod
  public void openGps(PluginCall call) {
    Intent i = new Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS);
    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
    try { getContext().startActivity(i); } catch (Exception e) { openApp(); }
    call.resolve();
  }

  @PluginMethod
  public void openAppSettings(PluginCall call) { openApp(); call.resolve(); }

  @PluginMethod
  public void openUrl(PluginCall call) {
    String url = call.getString("url", "");
    String mime = call.getString("mime", "");
    if (url == null || !url.startsWith("https://aggarwal-glass.sh-spectre.com/")) { call.reject("Not allowed"); return; }
    Intent i = new Intent(Intent.ACTION_VIEW);
    if (mime != null && mime.length() > 0) i.setDataAndType(Uri.parse(url), mime); else i.setData(Uri.parse(url));
    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
    try { getContext().startActivity(i); call.resolve(); return; } catch (Exception e) { /* no app takes this type from a link: use the browser */ }
    Intent j = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
    j.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
    try { getContext().startActivity(j); call.resolve(); } catch (Exception e) { call.reject("No app can open this file"); }
  }

  private void openApp() {
    Intent i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getContext().getPackageName()));
    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
    getContext().startActivity(i);
  }
}
