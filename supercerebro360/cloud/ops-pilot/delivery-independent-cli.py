"""Thin local launcher for the existing single WORK01 queue, no network or credentials."""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path,help='explicit new/private laboratory directory')
    p.add_argument('action',choices=('init','admit','read','serve'))
    p.add_argument('--seconds',type=int,default=30,help='bounded worker lifetime (1-120 s)')
    p.add_argument('--authority-seconds',type=int,default=120,help='local synthetic approval window (1-300 s)')
    a=p.parse_args()
    root=a.root.absolute()
    if a.action=='init':
        root.mkdir(mode=0o700)
        for name in ('lab-only','independent-work-lab'):
            with (root/name).open('x'):pass
        print('LAB_ROOT_READY')
        return 0
    if root.resolve(strict=True)!=root or root.stat().st_mode&0o077 or not all((root/n).is_file() for n in ('lab-only','independent-work-lab')):
        raise SystemExit('private marked lab root required')
    if not 1<=a.seconds<=120 or not 1<=a.authority_seconds<=300:
        raise SystemExit('invalid laboratory bound')
    if a.action=='serve':
        # A separate bounded OS process (can be supervised by the existing host).
        # It has no dependence on an open CLI, ChatGPT, browser or listening port.
        os.execv(sys.executable,[sys.executable,'-B',str(HERE/'delivery-worker.py'),str(root),
            '--independent-serve',f'--seconds={a.seconds}'])
    # Ephemeral, randomly generated IPC capability for this local process only.
    key=secrets.token_hex(32)
    expiry=time.time_ns()//1_000_000+a.authority_seconds*1000
    args=['node',str(HERE/'delivery-lab.mjs'),str(root),'--independent-queue',f'--authority-until-ms={expiry}']
    try:
        r=subprocess.run(args,input=key+'\n'+json.dumps({'key':key,'op':'click' if a.action=='admit' else 'read'})+'\n',
                         capture_output=True,text=True,timeout=8,check=True)
        reply=json.loads(r.stdout)
        if reply.get('state') not in ('ready','queued','verified','disabled','denied','readback_required','authorization_expired'):
            raise ValueError('unrecognized reply')
        if reply.get('state')!='verified' and set(reply)!= {'state'}:
            raise ValueError('unexpected receipt')
        print(json.dumps(reply,ensure_ascii=False))
        return 0 if reply['state'] in ('ready','queued','verified','disabled') else 2
    except (subprocess.SubprocessError,ValueError,OSError):
        # Do not resubmit after a deadline or lost reply. Read the same queue later.
        print('{"state":"readback_required"}')
        return 2

if __name__=='__main__':
    raise SystemExit(main())
