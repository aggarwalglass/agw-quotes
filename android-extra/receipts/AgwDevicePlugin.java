package in.agwgroup.receipts;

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

/* AGW Receipts (19 Dec 2026, Lakshay): the app does not work unless location is "Allow all the time", GPS is on,
   notifications are allowed and battery optimisation is off for the app. status() tells the web app what is missing;
   the open* methods take the user straight to the right settings screen. */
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

  private void openApp() {
    Intent i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getContext().getPackageName()));
    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
    getContext().startActivity(i);
  }
}
