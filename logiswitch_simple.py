#!/usr/bin/env python3
"""Logiswitch Simple - Ctrl+Shift+1/2/3 device switcher with clipboard sync."""
import hid,json,os,time,threading,logging,sys
logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s')
log=logging.getLogger('logiswitch')

CONFIG_PATH=os.path.expanduser('~/.logiswitch/config.json')
config={}
if os.path.exists(CONFIG_PATH):
    with open(CONFIG_PATH) as f: config=json.load(f)

DEVICES=[]
for d in config.get('devices',[{"pid":"0xB35B","name":"MX Keys","feature_idx":"0x09"},{"pid":"0xB023","name":"MX Master 3","feature_idx":"0x0A"}]):
    pid=int(d['pid'],16) if isinstance(d['pid'],str) else d['pid']
    feat=int(d['feature_idx'],16) if isinstance(d['feature_idx'],str) else d['feature_idx']
    DEVICES.append((pid,d['name'],feat))

clipboard_sync=None
if config.get('relay_url') and config.get('api_key') and config.get('encryption_key'):
    try:
        sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
        from clipboard_sync import ClipboardSync
        clipboard_sync=ClipboardSync(config['relay_url'],config['api_key'],config['encryption_key'],config['machine_id'])
        if clipboard_sync.enabled: log.info('Clipboard sync enabled (machine_id=%s)',config['machine_id'])
        else: clipboard_sync=None;log.warning('Clipboard sync deps missing')
    except ImportError as e: log.warning('clipboard_sync import failed: %s',e)

channel_machines=config.get('channel_machines',{})

def switch_to_host(host_index):
    log.info('Switching to host %d (channel %d)',host_index,host_index+1)
    if clipboard_sync:
        try: clipboard_sync.push_clipboard()
        except Exception as e: log.error('Clipboard push failed: %s',e)
    for pid,name,feat_idx in DEVICES:
        devs=hid.enumerate(0x046D,pid)
        path=None
        for d in devs:
            if d.get('usage_page',0)==0xFF43: path=d['path'];break
        if not path: log.warning('%s: no FF43 interface',name);continue
        try:
            h=hid.device();h.open_path(path);h.set_nonblocking(1)
            msg=[0x11,0xFF,feat_idx,(0x01<<4)|0x0E,host_index]+[0]*15
            h.write(msg);log.info('%s: switched to host %d',name,host_index);h.close()
        except Exception as e: log.error('%s: %s',name,e)
        time.sleep(0.1)

def start_hotkey_listener():
    import Quartz
    from Quartz import (CGEventTapCreate,kCGSessionEventTap,kCGHeadInsertEventTap,kCGEventKeyDown,CGEventTapEnable,CFMachPortCreateRunLoopSource,CFRunLoopGetCurrent,CFRunLoopAddSource,CFRunLoopRun,kCFRunLoopCommonModes,CGEventGetIntegerValueField,CGEventGetFlags,kCGKeyboardEventKeycode)
    KEYCODE_MAP={18:0,19:1,20:2}
    def callback(proxy,event_type,event,refcon):
        try:
            kc=CGEventGetIntegerValueField(event,kCGKeyboardEventKeycode);fl=CGEventGetFlags(event)
            if (fl&0x00040000) and (fl&0x00020000) and kc in KEYCODE_MAP:
                host=KEYCODE_MAP[kc];log.info('Hotkey: Ctrl+Shift+%d',host+1)
                threading.Thread(target=switch_to_host,args=(host,),daemon=True).start()
        except Exception as e: log.error('Callback error: %s',e)
        return event
    tap=CGEventTapCreate(kCGSessionEventTap,kCGHeadInsertEventTap,0,Quartz.CGEventMaskBit(kCGEventKeyDown),callback,None)
    if tap is None: log.error('Failed to create event tap. Run with sudo.');return
    src=CFMachPortCreateRunLoopSource(None,tap,0);loop=CFRunLoopGetCurrent()
    CFRunLoopAddSource(loop,src,kCFRunLoopCommonModes);CGEventTapEnable(tap,True)
    log.info('Hotkey listener active: Ctrl+Shift+1/2/3')
    if clipboard_sync:
        def watch():
            last=set()
            while True:
                time.sleep(2)
                try:
                    cur=set()
                    for pid,n,f in DEVICES:
                        if any(d.get('usage_page',0)==0xFF43 for d in hid.enumerate(0x046D,pid)): cur.add(pid)
                    if (cur-last) and last:
                        for ch,mid in channel_machines.items():
                            if mid!=config.get('machine_id',''):
                                try: time.sleep(1);clipboard_sync.pull_clipboard(mid)
                                except: pass
                                break
                    last=cur
                except: pass
        threading.Thread(target=watch,daemon=True).start()
    CFRunLoopRun()

if __name__=='__main__':
    log.info('Logiswitch Simple starting...')
    for pid,name,feat_idx in DEVICES:
        found=any(d.get('usage_page',0)==0xFF43 for d in hid.enumerate(0x046D,pid))
        log.info('%s: %s',name,'found' if found else 'NOT FOUND')
    log.info('Starting hotkey listener (Ctrl+Shift+1/2/3)...')
    start_hotkey_listener()
