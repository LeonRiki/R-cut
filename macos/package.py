"""Build a local, ad-hoc signed arm64 drag-install DMG. Run with .smart-venv/bin/python."""
import os, plistlib, re, shutil, subprocess, sys, tempfile
from pathlib import Path

version=os.environ.get('RCUT_VERSION','1.1.1')
root=Path(__file__).resolve().parents[1]
run=subprocess.check_call
def capture(*args):
    return subprocess.check_output(args,text=True)

def relocate(source, dest, seen, licenses):
    src=source.resolve()
    if dest in seen:
        if seen[dest]!=src: raise RuntimeError('Library collision: '+str(dest))
        return
    seen[dest]=src
    shutil.copy2(src,dest);dest.chmod(0o755)
    if '/Cellar/' in str(src):
        base=Path(str(src).split('/Cellar/')[0]+'/Cellar')
        formula,ver=src.relative_to(base).parts[:2]
        for mask in ['LICENSE*','COPYING*','COPYRIGHT*','sbom.spdx.json']:
            for f in (base/formula/ver).glob(mask):
                if f.is_file():
                    folder=licenses/formula;folder.mkdir(exist_ok=True)
                    shutil.copy2(f,folder/f.name)
    cmds=[]
    if dest.suffix=='.dylib':cmds+=['-id','@loader_path/'+dest.name]
    for ln in capture('otool','-L',str(src)).splitlines()[1:]:
        name=ln.strip().split(' (compatibility')[0]
        if name.startswith(('/System/','/usr/lib/')):continue
        path=Path(name.replace('@loader_path',str(src.parent)))
        if name.startswith('@rpath/'):
            path=src.parent/Path(name).name
        if path.resolve()==src:continue
        if not path.is_file():raise RuntimeError('Unresolved library '+name+' in '+str(src))
        target=dest.parent/path.name
        relocate(path,target,seen,licenses)
        cmds+=['-change',name,'@loader_path/'+target.name]
    if cmds:run(['install_name_tool',*cmds,str(dest)],stderr=subprocess.DEVNULL)
    run(['codesign','--force','--sign','-',str(dest)],stderr=subprocess.DEVNULL)

def build(stage,frozen):
    contents=stage/'接片剪片.app/Contents';res=contents/'Resources'
    exe=contents/'MacOS/Studio';exe.parent.mkdir(parents=True);res.mkdir()
    media=contents/'Helpers/media';media.mkdir(parents=True)
    licenses=res/'Licenses';licenses.mkdir()
    shutil.copy2(root/'macos/StudioIcon.icns',res/'StudioIcon.icns')
    shutil.copytree(frozen,res/'studio-service',symlinks=True)
    seen={}
    for name in ('ffmpeg','ffprobe'):relocate(Path(shutil.which(name)),media/name,seen,licenses)
    for name in ['workspace.html','index.html','trim.html','README.md']:
        shutil.copy2(root/name,res/name)
    for metadata in Path(sys.prefix).glob('lib/python*/site-packages/*.dist-info'):
        for f in metadata.rglob('*'):
            if f.is_file() and any(k in str(f.relative_to(metadata)).lower() for k in ('license','copying','copyright')):
                dst=licenses/metadata.name/f.relative_to(metadata);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,dst)
    run(['xcrun','clang','-arch','arm64','-mmacosx-version-min=15.0','-fobjc-arc','-framework','Cocoa','-framework','WebKit',str(root/'macos/Studio.m'),'-o',str(exe)])
    info=dict(CFBundleExecutable='Studio',CFBundleName='接片剪片',CFBundleIdentifier='local.video.merge.studio',
              CFBundlePackageType='APPL',CFBundleIconFile='StudioIcon.icns',CFBundleVersion=version,CFBundleShortVersionString=version,LSMinimumSystemVersion='15.0',
              NSPrincipalClass='NSApplication',CFBundleDevelopmentRegion='zh_CN',NSHighResolutionCapable=True,
              NSAppTransportSecurity={'NSAllowsLocalNetworking':True})
    (contents/'Info.plist').write_bytes(plistlib.dumps(info))
    app=contents.parent
    run(['codesign','--force','--deep','--sign','-',str(app)])
    run(['codesign','--verify','--deep','--strict',str(app)])
    (stage/'Applications').symlink_to('/Applications')

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='studio-build-') as t:
        tmp=Path(t);stage=tmp/'install';stage.mkdir()
        if len(sys.argv)>1: frozen=Path(sys.argv[1])
        else:
            run([sys.executable,'-m','PyInstaller','--onedir','--name','studio-service','--collect-all','av','--paths',str(root),'--distpath',str(tmp/'dist'),'--workpath',str(tmp/'build'),'--specpath',str(tmp),str(root/'studio_service.py')])
            frozen=tmp/'dist/studio-service'
        build(stage,frozen)
        out=root/f'发行包/R-cut-{version}-mac-arm64.dmg';out.parent.mkdir(exist_ok=True)
        run(['hdiutil','create','-volname','接片剪片','-srcfolder',str(stage),'-fs','HFS+','-format','UDZO',str(out)])
        print(out)
