# SPDX-License-Identifier: GPL-3.0-or-later
"""User-local, signed Ubuntu Noble dependency provisioning for openExpress.

No apt install, maintainer scripts, sudo, system APT changes, or bundled binaries.
Download packages only when the corresponding import/load probe fails.
"""
from pathlib import Path
import argparse
import ctypes
import fcntl
import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile

PYTHON='/usr/bin/python3'
KEYRING=Path('/usr/share/keyrings/ubuntu-archive-keyring.gpg')
BASE=Path.home()/'.local/lib/openexpress-mtp'
ENV_KEYS=('LD_LIBRARY_PATH','PYTHONPATH','GI_TYPELIB_PATH','PYTHONNOUSERSITE')
ARCHES={'arm64':'aarch64-linux-gnu','amd64':'x86_64-linux-gnu','armhf':'arm-linux-gnueabihf'}
ALLOW={'libmtp9t64','libmtp-common','libusb-1.0-0','libgcrypt20','libgpg-error0',
       'libdbus-1-3','python3-dbus','python3-gi','gir1.2-glib-2.0','gir1.2-girepository-2.0',
       'libgirepository-1.0-1','libffi8'}
SONAMES={
    'libusb-1.0.so.0':'libusb-1.0-0','libgcrypt.so.20':'libgcrypt20','libgpg-error.so.0':'libgpg-error0',
    'libdbus-1.so.3':'libdbus-1-3','libgirepository-1.0.so.1':'libgirepository-1.0-1',
    'libffi.so.8':'libffi8',
}
PROBES={
    'usb':"""import ctypes
assert ctypes.sizeof(ctypes.c_void_p)==8, 'Direct MTP requires a 64-bit OS'
lib=ctypes.CDLL('libmtp.so.9')
for name in ('Init','Detect_Raw_Devices','Open_Raw_Device_Uncached','Get_Storage','Get_Files_And_Folders','Get_File_To_File_Descriptor','Release_Device','destroy_file_t'):
    getattr(lib,'LIBMTP_'+name)
""",
    'dbus':'import dbus; from dbus.mainloop.glib import DBusGMainLoop',
    'gi':'from gi.repository import GLib; assert GLib.MainContext.default() is not None',
    'ble':'import dbus; from dbus.mainloop.glib import DBusGMainLoop; from gi.repository import GLib; assert GLib.MainContext.default() is not None',
}

def paths(root=None,triplet=None):
    """Use only the selected app-local generation, not all previous libraries."""
    result=dict.fromkeys(ENV_KEYS,'')
    result['PYTHONNOUSERSITE']='1'
    if root is not None:
        root=Path(root)
        lib=root/'usr/lib'/triplet
        result.update(
            LD_LIBRARY_PATH=str(lib),
            PYTHONPATH=str(root/'usr/lib/python3/dist-packages'),
            GI_TYPELIB_PATH=os.pathsep.join(map(str,(lib/'girepository-1.0',root/'usr/lib/girepository-1.0'))),
        )
    return result

def clean_environment(values):
    env=os.environ.copy()
    for k in ENV_KEYS:
        env.pop(k,None)
    env.update(values)
    return env

def probe(feature,values):
    try:
        process=subprocess.run([PYTHON,'-B','-c',PROBES[feature]],env=clean_environment(values),
            capture_output=True,text=True,timeout=15)
        return process.returncode==0,(process.stderr or process.stdout).strip()
    except (OSError,subprocess.TimeoutExpired) as exc:
        return False,type(exc).__name__

def arch_info():
    arch=subprocess.check_output(['dpkg','--print-architecture'],text=True,timeout=10).strip()
    triplet=sysconfig.get_config_var('MULTIARCH')
    if arch not in ARCHES or triplet!=ARCHES[arch]:
        raise RuntimeError(f'Unsupported CPU/Python combination: {arch}/{triplet}')
    return arch,triplet

def noble():
    """Only permit Noble packages on a matching Ubuntu Touch base."""
    try:
        release={}
        for line in Path('/etc/os-release').read_text().splitlines():
            if '=' in line and not line.startswith('#'):
                k,v=line.split('=',1)
                release[k]=v.strip('"\'')
        if release.get('VERSION_CODENAME')=='noble' or release.get('UBUNTU_CODENAME')=='noble':
            return True
        if release.get('VERSION_ID')=='24.04' and release.get('ID') in ('ubuntu','ubports','ubuntu-touch'):
            return True
        # Some Ubuntu Touch system images use their own release naming.
        if release.get('ID') in ('ubuntu','ubports','ubuntu-touch'):
            found=subprocess.run(['click','framework','list'],capture_output=True,text=True,timeout=10)
            return found.returncode==0 and 'ubuntu-touch-24.04-1.x' in found.stdout
    except (OSError,subprocess.TimeoutExpired):
        pass
    return False

def apt_quote(value):
    return '"'+str(value).replace('\\','\\\\').replace('"','\\"')+'"'

class UbuntuPackages:
    """APT uses a fresh, private Noble index authenticated by the existing Ubuntu keyring."""
    def __init__(self,arch,workspace):
        self.arch=arch
        self.workspace=Path(workspace)
        self.initialized=False
        self.env=None
    def initialize(self):
        if self.initialized:
            return
        if not noble():
            raise RuntimeError('Automatic download is limited to Ubuntu 24.04.')
        if not KEYRING.is_file():
            raise RuntimeError('Ubuntu archive keyring is missing; cannot authenticate downloads.')
        w=self.workspace
        for p in ('lists/partial','cache/archives/partial','empty','packages'):
            (w/p).mkdir(parents=True,exist_ok=True)
        status=w/'status'
        status.touch()
        repo='https://archive.ubuntu.com/ubuntu' if self.arch=='amd64' else 'https://ports.ubuntu.com/ubuntu-ports'
        security='https://security.ubuntu.com/ubuntu' if self.arch=='amd64' else repo
        source=w/'sources.list'
        source.write_text(''.join(f'deb [arch={self.arch} signed-by={KEYRING}] {url} {suite} main\n'
            for url,suite in ((repo,'noble'),(repo,'noble-updates'),(security,'noble-security'))))
        cfg=w/'apt.conf'
        config={
            'Dir::Etc::main':'/dev/null','Dir::Etc::parts':w/'empty',
            'Dir::Etc::sourcelist':source,'Dir::Etc::sourceparts':w/'empty',
            'Dir::Etc::trusted':'/dev/null','Dir::Etc::trustedparts':w/'empty',
            'Dir::State':w,'Dir::State::lists':w/'lists','Dir::State::status':status,
            'Dir::Cache':w/'cache','Dir::Cache::archives':w/'cache/archives',
            'APT::Architecture':self.arch,'Acquire::Languages':'none',
            'Acquire::Retries':'1','Acquire::https::Timeout':'20',
            'Acquire::AllowInsecureRepositories':'false','APT::Get::AllowUnauthenticated':'false',
            'Acquire::Check-Valid-Until':'true','APT::Update::Error-Mode':'any',
            'Acquire::http::Timeout':'20','Acquire::AllowDowngradeToInsecureRepositories':'false',
        }
        cfg.write_text(''.join(f'{key} {apt_quote(value)};\n' for key,value in config.items())
                       + f'APT::Architectures {{ {apt_quote(self.arch)}; }};\n')
        self.env=clean_environment(paths())
        self.env.update(APT_CONFIG=str(cfg),LC_ALL='C')
        print('Retrieving authenticated Ubuntu 24.04 package metadata (user-local)…',flush=True)
        subprocess.run(['apt-get','update'],env=self.env,cwd=w,check=True,timeout=240)
        self.initialized=True
    def fetch(self,name,destination):
        if name not in ALLOW:
            raise RuntimeError('Unexpected dependency package')
        self.initialize()
        with tempfile.TemporaryDirectory(dir=self.workspace/'packages') as work:
            package=name if name=='libmtp-common' else name+':'+self.arch
            print(f'Downloading {package}…',flush=True)
            subprocess.run(['apt-get','download',package],cwd=work,env=self.env,check=True,timeout=120)
            files=list(Path(work).glob('*.deb'))
            if len(files)!=1:
                raise RuntimeError('Expected exactly one authenticated package')
            deb=files[0]
            def field(key):
                return subprocess.check_output(['dpkg-deb','-f',str(deb),key],text=True,timeout=15).strip()
            if field('Package')!=name or field('Architecture') not in (self.arch,'all'):
                raise RuntimeError('Package name or architecture mismatch')
            # Extract the data only: never invoke package maintainer scripts or install udev rules.
            subprocess.run(['dpkg-deb','-x',str(deb),str(destination)],check=True,timeout=45)
            print(f'Extracted {name} {field("Version")} into openExpress local dependencies.',flush=True)

def find_usable(feature,base,triplet):
    # Prefer the OS first, then a previously validated local generation.
    candidates=[None]
    root=base/'deps-managed'
    if root.is_dir():
        candidates += sorted((p for p in root.glob(feature+'-*') if p.is_dir() and not p.is_symlink()),
                             key=lambda p:p.stat().st_mtime,reverse=True)
    # Respect the manual extraction location used by earlier troubleshooting.
    if feature=='usb' and (base/'deps').is_dir():
        candidates.append(base/'deps')
    for candidate in candidates:
        values=paths(candidate,triplet)
        ok,_=probe(feature,values)
        if ok:
            return values, 'system' if candidate is None else 'local'
    return None,None

def provision(feature,base,triplet,provider):
    """Stage atomically; failed or incomplete packages never become active."""
    root=base/'deps-managed'
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix='.staging-',dir=root))
    try:
        values=paths(stage,triplet)
        installed=set()
        def add(names):
            for name in names:
                if name not in installed:
                    provider.fetch(name,stage)
                    installed.add(name)
        if feature=='usb':
            add(['libmtp9t64','libmtp-common'])
        else:
            if sys.version_info[:2]!=(3,12):
                raise RuntimeError('Noble Python bindings require Python 3.12.')
            if not probe('dbus',values)[0]:
                add(['python3-dbus'])
            if not probe('gi',values)[0]:
                add(['python3-gi','gir1.2-glib-2.0','gir1.2-girepository-2.0'])
        # Fetch a second-level library only if the ABI loader actually reports it missing.
        # Do not replace libc, GLib, system daemons, kernel modules or Qt.
        for _ in range(len(SONAMES)+1):
            ok,detail=probe(feature,values)
            if ok:
                dest=root/(feature+'-'+stage.name.removeprefix('.staging-'))
                stage.rename(dest)
                moved=paths(dest,triplet)
                if not probe(feature,moved)[0]:
                    shutil.rmtree(dest)
                    raise RuntimeError('Dependency probe failed after moving staged files')
                return moved
            needed=[pkg for soname,pkg in SONAMES.items() if soname in detail and pkg not in installed]
            if not needed:
                raise RuntimeError('Dependency load failed: '+detail.splitlines()[-1][:300] if detail else 'Dependency load failed.')
            add(needed)
        raise RuntimeError('Dependency load retry limit reached.')
    finally:
        if stage.exists():
            shutil.rmtree(stage)

def write_env(feature,base,values):
    target=base/(feature+'.env')
    with tempfile.NamedTemporaryFile(mode='w',dir=base,prefix='.env-',delete=False) as f:
        temp=Path(f.name)
        for key in ENV_KEYS:
            f.write(f'{key}={apt_quote(values[key])}\n')
    try:
        os.chmod(temp,0o600)
        os.replace(temp,target)
    finally:
        temp.unlink(missing_ok=True)

def configure(base=BASE,offline=False,check=False):
    base=Path(base)
    if os.getuid()==0:
        raise RuntimeError('Run dependency setup as the normal phone user, not root.')
    arch,triplet=arch_info()
    if not check:
        base.mkdir(mode=0o700,parents=True,exist_ok=True)
    failures=[]
    with tempfile.TemporaryDirectory(prefix='openexpress-apt-') as workspace:
        provider=UbuntuPackages(arch,workspace)
        provider_failed=False
        for feature in ('usb','ble'):
            label='USB/MTP' if feature=='usb' else 'Bluetooth'
            values,origin=find_usable(feature,base,triplet)
            if values is None and not check and not offline and not provider_failed and (feature!='usb' or ctypes.sizeof(ctypes.c_void_p)==8):
                try:
                    values=provision(feature,base,triplet,provider)
                    origin='local (new)'
                except (OSError,RuntimeError,subprocess.SubprocessError) as exc:
                    print(f'{label}: {exc}',file=sys.stderr,flush=True)
                    # Do not repeat a failed APT index request for the next feature.
                    if not provider.initialized:
                        provider_failed=True
            if values is None:
                failures.append(feature)
                print(f'{label}: dependency unavailable. '+('Only GVfs USB mounting can work.' if feature=='usb' else 'Bluetooth helper will report missing dependencies.'),flush=True)
                values=paths()
            else:
                print(f'{label}: dependencies OK ({origin})',flush=True)
            if not check:
                write_env(feature,base,values)
    return not failures

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offline',action='store_true',help='Use existing system/local dependencies only.')
    parser.add_argument('--check',action='store_true',help='Test existing dependencies; do not install or change service configuration.')
    args=parser.parse_args()
    try:
        if os.getuid()==0:
            raise RuntimeError("Run dependency setup as the normal phone user, not root.")
        if args.check:
            ok=configure(offline=True,check=True)
        else:
            BASE.mkdir(mode=0o700,parents=True,exist_ok=True)
            with (BASE/'dependency.lock').open('w') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                ok=configure(offline=args.offline)
        return 0 if ok else 1
    except (OSError,RuntimeError,subprocess.SubprocessError) as exc:
        print(f'Dependency setup: {exc}',file=sys.stderr,flush=True)
        return 1

if __name__=='__main__':
    os.umask(0o077)
    sys.exit(main())
