import testmode  # noqa: F401  (first: no connection off this computer)
import json
import socket
import struct
import sys
import threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from server import fetch_machine_health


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


def mock(listener):
    conn,_=listener.accept()
    with conn:
        header=bytearray()
        while not header.endswith(b'\r\n\r\n'): header.extend(recv_exact(conn,1))
        conn.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
        req=json.loads(read_client_text_frame(conn)); assert req['tp']=='req:ota-settings'
        send_text(conn,{'tp':'res:ota-settings','latestVersion':'1.8.1','displayVersion':'1.8.1','controllerVersion':'1.8.1','hardware':'Pro','displayUpdateAvailable':False,'controllerUpdateAvailable':False,'channel':'stable','updating':False})
        send_text(conn,{'tp':'evt:ota-progress','phase':3,'progress':42})
        for i in range(6):
            warn=[{'k':'water','l':1,'a':i>=3}] if i==0 else None
            sys_state={'s':'ready','m':'','c':0} if i==0 else None
            msg={'tp':'evt:status','ct':93.0+i*0.01,'tt':93.0,'pr':0.01*(i%2),'fl':0.0,'pt':0.0,'m':0,'p':'Test','cp':True,'cd':True}
            if warn is not None: msg['warn']=warn
            if sys_state is not None: msg['sys']=sys_state
            send_text(conn,msg)
        # Client will finish its passive sample window after these frames.
        try:
            while conn.recv(1024):
                pass
        except Exception:
            pass


listener=socket.socket(socket.AF_INET,socket.SOCK_STREAM);listener.bind(('127.0.0.1',0));listener.listen(1)
port=listener.getsockname()[1]
t=threading.Thread(target=mock,args=(listener,),daemon=True);t.start()
health=fetch_machine_health(f'127.0.0.1:{port}',timeout=2.5,sample_seconds=1.0)
assert health['connected'] is True
assert len(health['status_samples'])>=4
assert health['ota']['displayVersion']=='1.8.1'
assert health['ota_progress']=={'phase':3,'progress':42}
assert health['status_samples'][0]['sys']=={'s':'ready','m':'','c':0}
assert health['status_samples'][0]['warn']==[{'k':'water','l':1,'a':False}]
assert health['passive'] is True
listener.close()
print('Machine health WebSocket test passed.')
