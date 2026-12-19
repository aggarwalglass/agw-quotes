package in.agwgroup.receipts;

import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
  @Override
  public void onCreate(Bundle savedInstanceState) {
    registerPlugin(AgwDevicePlugin.class);
    super.onCreate(savedInstanceState);
  }
}
