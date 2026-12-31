import ast
import unittest

# load only the vvg helper, so the test needs none of the uploader's device dependencies
_src = open(__file__.replace("tests/test_upload_wifi.py", "uploader.py")).read()
_fn = next(n for n in ast.parse(_src).body if isinstance(n, ast.FunctionDef) and n.name == "default_gateway")
_ns: dict = {}
exec(compile(ast.Module([_fn], []), "uploader.py", "exec"), _ns)
default_gateway = _ns["default_gateway"]

HEADER = "Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n"


class TestUploadWifi(unittest.TestCase):
  def test_iphone_hotspot_gateway(self):
    table = HEADER + "wlan0\t00000000\t010A14AC\t0003\t0\t0\t600\t00000000\t0\t0\t0\n" + "wlan0\t000A14AC\t00000000\t0001\t0\t0\t600\tF0FFFFFF\t0\t0\t0\n"
    self.assertEqual(default_gateway(table), "172.20.10.1")

  def test_home_router_gateway(self):
    table = HEADER + "wlan0\t0044A8C0\t00000000\t0001\t0\t0\t600\t00FFFFFF\t0\t0\t0\n" + "wlan0\t00000000\t0144A8C0\t0003\t0\t0\t600\t00000000\t0\t0\t0\n"
    self.assertEqual(default_gateway(table), "192.168.68.1")

  def test_no_default_route(self):
    self.assertIsNone(default_gateway(HEADER))
    self.assertIsNone(default_gateway(""))


if __name__ == "__main__":
  unittest.main()
