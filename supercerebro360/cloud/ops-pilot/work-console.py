"""Single local owner action. No listening port or native provider."""
import argparse
import runpy
from pathlib import Path

def main():
    parser=argparse.ArgumentParser(description='WORK01 · Una orden local de laboratorio')
    parser.add_argument('action',choices=['panel','iniciar','consultar','detener'],nargs='?',default='panel')
    args=parser.parse_args()
    root=Path.home()/'.sjm-work01-lab'
    root.mkdir(mode=0o700,exist_ok=True)
    if root.is_symlink() or root.stat().st_mode & 0o077:
        raise SystemExit('Se requiere un directorio local privado.')
    kit=runpy.run_path(str(Path(__file__).with_name('delivery-acceptance.py')))
    lab=kit['Lab'](root,'--automatic')
    try:
        if args.action=='panel':
            with kit['sync_playwright']() as p:
                browser=p.chromium.launch(headless=False)
                try:
                    page=kit['surface'](browser,lab)
                    page.wait_for_event('close',timeout=0)
                finally:
                    browser.close()
            return
        state=lab.call({'iniciar':'click','consultar':'read','detener':'rollback'}[args.action])
        print(kit['LABELS'][state])
        if args.action=='detener':
            print('Ingreso cerrado. Se conserva el intento existente.')
        if state=='queued' and args.action=='iniciar':
            state=lab.call('read')
            print(kit['LABELS'][state])
        if state in ('readback_required','denied'):
            raise SystemExit(2)
    finally:
        lab.close()

if __name__=='__main__':
    if not __debug__: raise SystemExit('Se requieren comprobaciones activas.')
    main()
