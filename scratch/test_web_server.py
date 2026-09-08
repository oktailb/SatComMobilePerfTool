import urllib.request
import json
import time
from core.telemetry import TelemetryManager
from core.mobile_telemetry import MobileTelemetryReceiver, get_network_interfaces

print('[1] Listing all network interfaces discovered:', flush=True)
for lbl, ip in get_network_interfaces():
    print('   -', lbl, '->', ip, flush=True)

print('\n[2] Initializing MobileTelemetryReceiver & Auto-Starting Web Server on port 8080...', flush=True)
tel = TelemetryManager()
rec = MobileTelemetryReceiver(tel)
rec.start_web_server(port=8080)
time.sleep(0.5)

print('\n[3] Testing GET http://127.0.0.1:8080/ ...', flush=True)
req = urllib.request.Request('http://127.0.0.1:8080/')
with urllib.request.urlopen(req, timeout=2.0) as resp:
    html = resp.read().decode('utf-8')
    assert 'AIRBUS HELICOPTERS' in html, 'HTML page content missing'
    print(f'   -> OK (Status: {resp.status}, Size: {len(html)} bytes)', flush=True)

print('\n[4] Testing GET http://127.0.0.1:8080/ping ...', flush=True)
req_ping = urllib.request.Request('http://127.0.0.1:8080/ping')
with urllib.request.urlopen(req_ping, timeout=2.0) as resp:
    ping_data = json.loads(resp.read().decode('utf-8'))
    print('   -> OK (Ping response:', ping_data, ')', flush=True)

print('\n[5] Testing POST http://127.0.0.1:8080/telemetry ...', flush=True)
payload = {'heading': 142.5, 'pitch': 3.2, 'roll': -5.1, 'lat': 43.4367, 'lon': 5.2150, 'alt_m': 35.0}
post_body = json.dumps(payload).encode('utf-8')
req_post = urllib.request.Request('http://127.0.0.1:8080/telemetry', data=post_body, headers={'Content-Type': 'application/json'}, method='POST')
with urllib.request.urlopen(req_post, timeout=2.0) as resp:
    post_res = json.loads(resp.read().decode('utf-8'))
    print('   -> OK (POST response:', post_res, ')', flush=True)

time.sleep(0.2)
print('\n[6] Verifying Telemetry update in TelemetryManager...', flush=True)
st = tel.get_state()
print(f'   -> Heading: {st.heading_deg}° | Pitch: {st.pitch_deg}° | Roll: {st.roll_deg}°', flush=True)
print(f'   -> Latitude: {st.latitude_deg}° | Longitude: {st.longitude_deg}°', flush=True)
print(f'   -> Packets received: {rec.packet_count}', flush=True)

rec.stop()
print('\n[TEST COMPLETED SUCCESSFULLY]', flush=True)
