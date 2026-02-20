import base64,hashlib,json,logging,os,platform,subprocess,tempfile,time
from pathlib import Path
from typing import Optional,Tuple
log=logging.getLogger('clipboard_sync')
try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except ImportError:
    AESGCM=None
try:
    import requests
except ImportError:
    requests=None
IS_MAC=platform.system()=="Darwin"
IS_WINDOWS=platform.system()=="Windows"

class ClipboardSync:
    def __init__(self,relay_url,api_key,encryption_key,machine_id):
        self.relay_url=relay_url.rstrip('/')
        self.api_key=api_key
        self.machine_id=machine_id
        self._aes_key=hashlib.sha256(encryption_key.encode()).digest()
        self.enabled=AESGCM is not None and requests is not None

    def _encrypt(self,plaintext):
        nonce=os.urandom(12)
        return AESGCM(self._aes_key).encrypt(nonce,plaintext,None),nonce

    def _decrypt(self,ciphertext,nonce):
        return AESGCM(self._aes_key).decrypt(nonce,ciphertext,None)

    def get_clipboard(self):
        if IS_MAC:
            return self._get_clipboard_mac()
        elif IS_WINDOWS:
            return self._get_clipboard_windows()
        return "text",b"",None

    def _get_clipboard_mac(self):
        try:
            r=subprocess.run(['osascript','-e','try\nset f to POSIX path of (the clipboard as <<class furl>>)\nreturn f\nend try'],capture_output=True,text=True,timeout=5)
            if r.returncode==0 and r.stdout.strip() and os.path.exists(r.stdout.strip()):
                fp=r.stdout.strip()
                with open(fp,'rb') as f: data=f.read()
                return "file",data,os.path.basename(fp)
        except: pass
        try:
            with tempfile.NamedTemporaryFile(suffix='.png',delete=False) as tmp:
                tp=tmp.name
            subprocess.run(['osascript','-e','use framework "AppKit"\nset pb to current application\'s NSPasteboard\'s generalPasteboard()\nset d to pb\'s dataForType:(current application\'s NSPasteboardTypePNG)\nif d is not missing value then\nd\'s writeToFile:"'+tp+'" atomically:true\nend if'],capture_output=True,timeout=5)
            if os.path.exists(tp) and os.path.getsize(tp)>0:
                with open(tp,'rb') as f: data=f.read()
                os.unlink(tp)
                return "image",data,"clipboard.png"
            os.unlink(tp)
        except: pass
        try:
            r=subprocess.run(['pbpaste'],capture_output=True,timeout=5)
            if r.returncode==0 and r.stdout:
                return "text",r.stdout,None
        except: pass
        return "text",b"",None

    def _get_clipboard_windows(self):
        try:
            r=subprocess.run(['powershell','-c','Get-Clipboard'],capture_output=True,timeout=5)
            if r.returncode==0 and r.stdout:
                return "text",r.stdout,None
        except: pass
        return "text",b"",None

    def set_clipboard(self,content_type,data,filename=None):
        if IS_MAC: self._set_clipboard_mac(content_type,data,filename)
        elif IS_WINDOWS: self._set_clipboard_windows(content_type,data,filename)

    def _set_clipboard_mac(self,content_type,data,filename=None):
        if content_type=="text":
            p=subprocess.Popen(['pbcopy'],stdin=subprocess.PIPE)
            p.communicate(data)
        elif content_type=="image":
            with tempfile.NamedTemporaryFile(suffix='.png',delete=False) as tmp:
                tmp.write(data);tp=tmp.name
            subprocess.run(['osascript','-e','set the clipboard to (read POSIX file "'+tp+'" as <<class PNGf>>)'],timeout=5)
            os.unlink(tp)
        elif content_type=="file":
            td=tempfile.mkdtemp();fp=os.path.join(td,filename or "clipboard_file")
            with open(fp,'wb') as f: f.write(data)
            subprocess.run(['osascript','-e','set the clipboard to POSIX file "'+fp+'"'],timeout=5)

    def _set_clipboard_windows(self,content_type,data,filename=None):
        if content_type=="text":
            subprocess.run(['powershell','-c','Set-Clipboard -Value "'+data.decode("utf-8",errors="replace")+'"'],timeout=5)
        elif content_type in ("image","file"):
            td=tempfile.mkdtemp();fp=os.path.join(td,filename or "clipboard_file")
            with open(fp,'wb') as f: f.write(data)
            log.info("File saved to %s",fp)

    def push_clipboard(self):
        if not self.enabled: return
        try:
            ct,data,fn=self.get_clipboard()
            if not data: return
            ciph,nonce=self._encrypt(data)
            r=requests.post(f"{self.relay_url}/clip",json={"machine_id":self.machine_id,"data":base64.b64encode(ciph).decode(),"content_type":ct,"filename":fn,"nonce":base64.b64encode(nonce).decode(),"size":len(data)},headers={"Authorization":f"Bearer {self.api_key}"},timeout=10,verify=False)
            if r.status_code==200: log.info("Pushed %s (%d bytes)",ct,len(data))
            else: log.error("Push failed: %d",r.status_code)
        except Exception as e: log.error("Push error: %s",e)

    def pull_clipboard(self,source_machine_id):
        if not self.enabled: return
        try:
            r=requests.get(f"{self.relay_url}/clip/{source_machine_id}",headers={"Authorization":f"Bearer {self.api_key}"},timeout=10,verify=False)
            if r.status_code==404: return
            if r.status_code!=200: log.error("Pull failed: %d",r.status_code);return
            e=r.json()
            data=self._decrypt(base64.b64decode(e["data"]),base64.b64decode(e["nonce"]))
            self.set_clipboard(e["content_type"],data,e.get("filename"))
            log.info("Pulled %s (%d bytes) from %s",e["content_type"],len(data),source_machine_id)
        except Exception as e: log.error("Pull error: %s",e)
