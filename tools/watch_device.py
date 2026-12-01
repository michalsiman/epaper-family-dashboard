import serial, time, json, urllib.request
try:
    s = serial.Serial("/dev/ttyUSB0", 115200, timeout=0.2)
    s.setRTS(True); time.sleep(0.12); s.setRTS(False); s.close()
    print("board reset -> boot")
except Exception as e:
    print("reset failed:", e)
url = "http://192.168.1.50:8099/status"
end = time.time() + 110
seen = 0
while time.time() < end:
    try:
        d = json.load(urllib.request.urlopen(url, timeout=5))
        rt = d.get("requests_total", 0)
        if rt > seen:
            print("  >>> DEVICE REQUEST:", json.dumps(d.get("last_request"), ensure_ascii=False))
            seen = rt
    except Exception as e:
        print("  poll err:", e)
    t = int(end - time.time())
    print(f"  ...čekám, zbývá {t}s, requests={seen}", flush=True)
    time.sleep(5)
print("HOTOVO, celkem requestů od desky:", seen)
