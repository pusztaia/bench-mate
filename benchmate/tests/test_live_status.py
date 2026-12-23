import testmode  # noqa: F401  (first: no connection off this computer)
import json
import socket
import struct
import sys
import threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from server import fetch_live_status


def recv_exact(conn, n):
    data=bytearray()
    while len(data)<n:
        chunk=conn.recv(n-len(data))
        if not chunk: raise RuntimeError('client disconnected')
        data.extend(chunk)
    return bytes(data)


def read_client_text_frame(conn):
    b1,b2=recv_exact(conn,2); assert (b1&0x0F)==1
    length=b2&0x7F
    if length==126: length=struct.unpack('!H',recv_exact(conn,2))[0]
    elif length==127: length=struct.unpack('!Q',recv_exact(conn,8))[0]
    mask=recv_exact(conn,4); payload=recv_exact(conn,length)
    return bytes(b^mask[i%4] for i,b in enumerate(payload)).decode()


def send_text(conn,obj):
    raw=json.dumps(obj).encode(); head=bytearray([0x81])
    if len(raw)<126: head.append(len(raw))
    else: head.extend([126]); head.extend(struct.pack('!H',len(raw)))
    conn.sendall(bytes(head)+raw)


def mock_single_message(listener):
    """Simulates the 1.8.x firmware line: one combined evt:status message."""
    conn,_=listener.accept()
    with conn:
        header=bytearray()
        while not header.endswith(b'\r\n\r\n'): header.extend(recv_exact(conn,1))
        conn.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
        for i in range(3):
            send_text(conn,{'tp':'evt:status','ct':93.0+i*0.1,'tt':93.0,'pr':6.0,'pt':9.0,'fl':2.1,'m':1,'p':'Test Profile','puid':'abc123','bta':1,'bt':0,'bc':True,'bw':0.0})
        try:
            while conn.recv(1024):
                pass
        except Exception:
            pass


def mock_split_messages(listener):
    """Simulates 1.9.0 / gaggimate-master's split shape: a slow state message plus fast telemetry messages."""
    conn,_=listener.accept()
    with conn:
        header=bytearray()
        while not header.endswith(b'\r\n\r\n'): header.extend(recv_exact(conn,1))
        conn.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
        send_text(conn,{'tp':'evt:status','m':1,'p':'Test Profile','puid':'abc123','bta':1,'bt':1,'bc':True,'warn':[{'k':'water','l':2,'a':True}],'sys':{'s':'ready','m':'','c':0}})
        send_text(conn,{'tp':'evt:ota-progress','phase':4,'progress':100})
        for i in range(3):
            send_text(conn,{'tp':'evt:status','ct':93.0+i*0.1,'tt':93.0,'pr':6.0+i*0.05,'pt':9.0,'fl':2.1,'process':{'a':1,'l':'Main Extraction','e':1200+i*500}})
        try:
            while conn.recv(1024):
                pass
        except Exception:
            pass


def run(mock_fn):
    listener=socket.socket(socket.AF_INET,socket.SOCK_STREAM);listener.bind(('127.0.0.1',0));listener.listen(1)
    port=listener.getsockname()[1]
    t=threading.Thread(target=mock_fn,args=(listener,),daemon=True);t.start()
    try:
        return fetch_live_status(f'127.0.0.1:{port}',timeout=3.0,sample_seconds=1.2)
    finally:
        listener.close()


# 1.8.x-style: everything already arrives in one evt:status message.
single = run(mock_single_message)
assert single['connected'] is True
assert single['passive'] is True
assert single['status']['ct'] == 93.2
assert single['status']['p'] == 'Test Profile'
assert single['status']['puid'] == 'abc123'
assert 'tp' not in single['status']

# 1.9.0 / gaggimate-master-style: fields split across multiple evt:status messages must merge.
split = run(mock_split_messages)
assert split['connected'] is True
assert split['message_count'] >= 4
assert split['status']['ct'] == 93.2, 'fast telemetry message should win for ct'
assert split['status']['p'] == 'Test Profile', 'slow state message field must survive the merge'
assert split['status']['puid'] == 'abc123'
assert split['status']['process']['l'] == 'Main Extraction'
assert split['status']['process']['e'] == 2200
assert split['status']['warn'] == [{'k':'water','l':2,'a':True}], 'warn from the slow state frame must survive the merge'
assert split['status']['sys'] == {'s':'ready','m':'','c':0}
assert split['ota_progress'] == {'phase':4,'progress':100}

print('Live status WebSocket test passed.')
