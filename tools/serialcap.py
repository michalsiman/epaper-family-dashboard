import serial, time, sys
port = sys.argv[1] if len(sys.argv)>1 else "/dev/ttyUSB0"
baud = int(sys.argv[2]) if len(sys.argv)>2 else 115200
dur  = float(sys.argv[3]) if len(sys.argv)>3 else 22
s = serial.Serial(port, baud, timeout=0.2)
s.dtr = False          # IO0 high -> boot app (NE bootloader)
s.rts = True           # EN low (reset)
time.sleep(0.15)
s.rts = False          # EN high -> run
s.reset_input_buffer()
end = time.time() + dur
got = False
while time.time() < end:
    data = s.read(4096)
    if data:
        got = True
        sys.stdout.write(data.decode("utf-8","replace")); sys.stdout.flush()
s.close()
if not got:
    print("\n[žádný výstup na UART/CH340 — logy jdou nejspíš na nativní USB-CDC]")
