# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only Garmin USB mass-storage discovery and mounting.

Never scans unrelated mounted drives or writes to the Garmin. UDisks is used
only for explicitly selected/trusted devices, and only for FAT/exFAT read-only
mounts. The optional CLI prompts via sudo for an exact Garmin block device.
"""
from dataclasses import dataclass
from pathlib import Path
import argparse
import os
import re
import shutil
import stat
import subprocess
import sys

USB_ROOT=Path('/sys/bus/usb/devices')
BLOCK_ROOT=Path('/sys/class/block')
MOUNTINFO=Path('/proc/self/mountinfo')
DEV_ROOT=Path('/dev')
MANUAL_ROOT=Path.home()/'.local/share/openexpress.private/usb-mounts'
FAT={'vfat','msdos','exfat'}
# fuseblk may be an already-mounted exFAT volume; require matching block source.
READ_FS=FAT|{'fuseblk'}
 
class MassError(RuntimeError):
    pass

def attr(path,key,default=''):
    try:
        return (Path(path)/key).read_text().strip()
    except OSError:
        return default

def interface_classes(usb):
    usb=Path(usb)
    # Access interfaces through both the physical sysfs directory and aliases.
    classes=set()
    for entry in list(usb.glob(usb.name+':*'))+list(usb.parent.glob(usb.name+':*')):
        value=attr(entry,'bInterfaceClass').lower()
        if value:
            classes.add(value)
    return classes

def garmins(root=USB_ROOT):
    found=[]
    for p in Path(root).iterdir() if Path(root).is_dir() else ():
        if attr(p,'idVendor').lower()!='091e':
            continue
        try:
            bus,addr=int(attr(p,'busnum')),int(attr(p,'devnum'))
        except ValueError:
            continue
        found.append((p,bus,addr))
    return found

def usb_device(bus,addr,root=USB_ROOT):
    found=[p for p,b,a in garmins(root) if (b,a)==(bus,addr)]
    if len(found)!=1:
        raise MassError('disconnected' if not found else 'ambiguous')
    return found[0]

@dataclass(frozen=True)
class Volume:
    node: Path
    sys_path: Path
    mm: tuple
    partition: int
    usb_address: tuple=()

def volumes(usb,root=BLOCK_ROOT,devroot=DEV_ROOT,verify_nodes=True):
    """Match only block nodes whose physical sysfs ancestor is this USB device."""
    usb=Path(usb).resolve(strict=True)
    found=[]
    if attr(usb,'idVendor').lower()!='091e':
        return []
    try:
        address=(int(attr(usb,'busnum')),int(attr(usb,'devnum')))
    except ValueError:
        return []
    root=Path(root)
    if not root.is_dir():
        return []
    for alias in root.iterdir():
        try:
            physical=alias.resolve(strict=True)
            if not physical.is_relative_to(usb):
                continue
            major,minor=map(int,attr(physical,'dev').split(':'))
            partition=int(attr(physical,'partition','0'))
            node=Path(devroot)/alias.name
            if verify_nodes:
                # Halium-based ports may expose nodes below /dev/block.
                alternatives=(node,Path(devroot)/'block'/alias.name,Path(devroot)/'block'/f'{major}:{minor}')
                node=next((candidate for candidate in alternatives if block_number(candidate)==(major,minor)),None)
                if node is None:
                    continue
            found.append(Volume(node,physical,(major,minor),partition,address))
        except (OSError,ValueError):
            continue
    # Prefer actual partitions over the corresponding whole disk. Superfloppy
    # Garmin volumes without a partition table remain candidates.
    parents={v.sys_path.parent for v in found if v.partition}
    return sorted((v for v in found if v.partition or v.sys_path not in parents),key=lambda v:str(v.node))

def unescape(value):
    # mountinfo encodes tabs, spaces, newlines and backslashes as octal sequences.
    return re.sub(r'\\([0-7]{3})',lambda m:chr(int(m.group(1),8)),value)

def block_number(path):
    try:
        st=Path(path).stat()
        if stat.S_ISBLK(st.st_mode):
            return os.major(st.st_rdev),os.minor(st.st_rdev)
    except OSError:
        pass
    return None

@dataclass(frozen=True)
class Mounted:
    volume: Volume
    root: Path
    readonly: bool

def mounts(candidates,info=MOUNTINFO):
    """Read kernel mountinfo; require a volume identity, not a path/label guess."""
    by_mm={v.mm:v for v in candidates}
    result=[]
    seen=set()
    if not by_mm:
        return []
    for line in Path(info).read_text().splitlines():
        try:
            left,right=line.split(' - ',1)
            fields=left.split()
            fstype,source,superopts=right.split()[:3]
            if fstype not in READ_FS or unescape(fields[3])!='/':
                continue
            mm=tuple(map(int,fields[2].split(':')))
            source=unescape(source)
            if fstype=='fuseblk':
                # FUSE has an anonymous major/minor; verify its block-device source.
                mm=block_number(source) if source.startswith('/dev/') else None
            if mm not in by_mm:
                continue
            root=Path(unescape(fields[4]))
            if not root.is_absolute() or root in seen or root.is_symlink() or not root.is_dir():
                continue
            readonly='ro' in fields[5].split(',') or 'ro' in superopts.split(',')
            seen.add(root)
            result.append(Mounted(by_mm[mm],root,readonly))
        except (IndexError,ValueError,OSError):
            continue
    return result

def current_volume(usb,volume):
    """Check that the exact USB path and block device still agree before use."""
    try:
        return volume in volumes(usb) if Path(usb).exists() else False
    except OSError:
        return False

def udisks_type(exe,volume):
    try:
        res=subprocess.run([exe,'info','--block-device',str(volume.node)],
                           capture_output=True,text=True,timeout=8)
        if res.returncode==0:
            match=re.search(r'^\s*IdType:\s*(\w+)\s*$',res.stdout,re.MULTILINE)
            if match:
                return match.group(1)
    except (OSError,subprocess.TimeoutExpired):
        pass
    return None

def ensure_mounted(usb,report=lambda phase:None):
    """Use existing mounts; attempt a non-interactive, read-only UDisks mount."""
    found=volumes(usb)
    if not found:
        raise MassError('mass-no-block')
    existing=mounts(found)
    mounted_ids={m.volume.mm for m in existing}
    exe=shutil.which('udisksctl')
    attempted=False
    if exe:
        for v in found:
            if v.mm in mounted_ids:
                continue
            if not current_volume(usb,v):
                raise MassError('disconnected')
            fs=udisks_type(exe,v)
            if fs not in FAT:
                continue
            report('mounting')
            attempted=True
            try:
                # The OS mediates authorization; never sudo or prompt from a service.
                subprocess.run([exe,'mount','--block-device',str(v.node),'--filesystem-type',fs,
                    '--options','ro,nosuid,nodev,noexec','--no-user-interaction'],
                    capture_output=True,text=True,timeout=25)
            except (OSError,subprocess.TimeoutExpired):
                continue
    # Do not trust the command's printed path. Re-enumerate the USB device and mount table.
    current=volumes(usb)
    if current!=found:
        raise MassError('disconnected')
    verified=mounts(current)
    # Our own requests were read-only. Existing user mounts may be read-write;
    # import still never writes. Refuse a newly appeared RW mount.
    verified=[m for m in verified if m.readonly or m.root in {old.root for old in existing}]
    if not verified:
        raise MassError('mass-mount-failed' if attempted else 'mass-mount-required')
    return verified

def child(folder,name):
    matches=[p for p in folder.iterdir() if p.name.casefold()==name.casefold()
             and not p.is_symlink() and p.is_dir()]
    if len(matches)>1:
        raise MassError('ambiguous')
    return matches[0] if matches else None

def activity_dirs(root):
    """Support Activity and HSA folders under Garmin, Primary/Garmin or root."""
    candidates=[root,child(root,'Primary')]
    found=[]
    for base in candidates:
        if base is None:
            continue
        garmin=child(base,'Garmin')
        for folder in (garmin,base):
            if folder is None:
                continue
            for name in ('Activity','Activities','HSA','Monitor','Monitoring','Sleep','HRVStatus','Metrics'):
                activity=child(folder,name)
                if activity and activity not in found:
                    found.append(activity)
    return found

def groups(usb,report=lambda phase:None,meta=None):
    """Build read-only entries for the proven Garmin-backed filesystem only."""
    from direct import Entry
    found=ensure_mounted(usb,report)
    report('listing')
    result=[]
    seen=set()
    for m in found:
        v=m.volume
        if not current_volume(usb,v):
            raise MassError('disconnected')
        # Multiple bind mounts for the same filesystem need scanning only once.
        if v.mm in seen:
            continue
        seen.add(v.mm)
        try:
            if meta is not None:
                # GPSMAP units may advertise only a generic USB product name.
                # Read model information solely from this verified volume.
                try:
                    import xmldevice
                    from oecommon import read
                    garmin=child(m.root,'Garmin')
                    if garmin and garmin.stat().st_dev==m.root.stat().st_dev:
                        xml=next(p for p in garmin.iterdir() if p.name.casefold()=='garmindevice.xml')
                        if not xml.is_symlink() and xml.stat().st_dev==m.root.stat().st_dev:
                            raw=read(xml,2**20)
                            if b'<!DOCTYPE' not in raw.upper() and b'<!ENTITY' not in raw.upper() and b'\x00' not in raw:
                                dev=xmldevice.parse(raw)
                                if dev.description:
                                    meta.update(model=dev.description,firmware=dev.software_version_str)
                except (OSError,ValueError,StopIteration,ImportError):
                    pass
                except Exception:
                    # A malformed device XML must not block FIT imports.
                    pass
            dirs=activity_dirs(m.root)
            for activity in dirs:
                # Reject nested mounts (or any unexpected cross-device traversal).
                volume_dev=m.root.stat().st_dev
                if activity.stat().st_dev!=volume_dev:
                    continue
                try:
                    if meta is not None:
                        usage=shutil.disk_usage(m.root)
                        if usage.total:
                            meta['space']=round(usage.free/2**30,2)
                except OSError:
                    pass
                entries=[]
                store='mass/'+str(v.node.name)+'/'+str(activity.relative_to(m.root))
                for p in activity.iterdir():
                    if p.suffix.lower()!='.fit' or p.is_symlink():
                        continue
                    st=p.stat()
                    if stat.S_ISREG(st.st_mode) and st.st_dev==volume_dev:
                        entries.append(Entry(p.name,st.st_size,p,store,st.st_mtime_ns))
                result.append(entries)
        except PermissionError as exc:
            raise MassError('mass-unreadable') from exc
    if not result:
        raise MassError('folder')
    return result

def fetch(usb,entry,out,reader,expected=None):
    """Revalidate the mounted Garmin identity before reading each file."""
    path=Path(entry.ref)
    found=volumes(usb)
    if expected is not None and (not found or any(v.usb_address!=expected for v in found)):
        raise MassError('disconnected')
    verified=mounts(found)
    if path.is_symlink() or not any(path.is_relative_to(m.root) and
            path.resolve().is_relative_to(m.root.resolve()) for m in verified):
        raise MassError('disconnected')
    out.write(reader(path))

def select():
    found=garmins()
    if len(found)!=1:
        raise MassError('Connect exactly one Garmin USB device.')
    usb,bus,addr=found[0]
    if '08' not in interface_classes(usb):
        raise MassError('This Garmin does not advertise USB Mass Storage.')
    candidates=volumes(usb)
    if not candidates:
        raise MassError('The kernel does not expose a Garmin block device yet.')
    return usb,candidates

def private_mountpoint(node):
    # Created by the normal user. Never mount onto a symlink or an arbitrary path.
    target=MANUAL_ROOT/node.name
    for p in (MANUAL_ROOT.parent,MANUAL_ROOT,target):
        if p.is_symlink():
            raise MassError('Refusing symlinked mount directory.')
        p.mkdir(mode=0o700,parents=True,exist_ok=True)
        if not p.is_dir() or p.stat().st_uid!=os.getuid():
            raise MassError('Refusing mount directory not owned by the current user.')
    if any(target.iterdir()):
        raise MassError('Mount directory is not empty.')
    return target

def manual_mount(writable=False):
    usb,found=select()
    existing=mounts(found)
    mounted_ids={m.volume.mm for m in existing}
    count=len(existing)
    for v in found:
        if v.mm in mounted_ids:
            print(f'{v.node}: already mounted.')
            continue
        if not current_volume(usb,v):
            raise MassError('Garmin disconnected or changed.')
        # Only ask sudo for detection and the read-only mount on this verified node.
        result=subprocess.run(['sudo','blkid','-p','-s','TYPE','-o','value','--',str(v.node)],
                              stdout=subprocess.PIPE,text=True,check=False)
        fs=result.stdout.strip()
        if result.returncode or fs not in FAT:
            print(f'{v.node}: no supported FAT/exFAT filesystem detected; skipped.')
            continue
        if not current_volume(usb,v):
            raise MassError('Garmin disconnected or changed.')
        dest=private_mountpoint(v.node)
        opts=f'{"rw" if writable else "ro"},nosuid,nodev,noexec,uid={os.getuid()},gid={os.getgid()},umask=077'
        print(f'Mounting verified Garmin {v.node} {"read-write" if writable else "read-only"} at {dest}…',flush=True)
        subprocess.run(['sudo','mount','-t',fs,'-o',opts,'--',str(v.node),str(dest)],check=True)
        if not any(m.root==dest and m.readonly!=writable for m in mounts([v])):
            raise MassError('Could not verify requested Garmin mount mode.')
        count+=1
    if not count:
        raise MassError('No Garmin FAT/exFAT volume mounted.')
    print('Garmin storage mounted. Open openExpress and use Devices.')

def manual_unmount():
    usb,found=select()
    for m in mounts(found):
        if m.root==MANUAL_ROOT/m.volume.node.name and current_volume(usb,m.volume):
            print(f'Unmounting {m.root}…',flush=True)
            subprocess.run(['sudo','umount','--',str(m.root)],check=True)
    print('Managed manual mounts released. Use OS eject for any other mounts.')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    options=parser.add_mutually_exclusive_group(required=True)
    options.add_argument('--list',action='store_true')
    options.add_argument('--mount',action='store_true')
    options.add_argument('--mount-rw',action='store_true',help='Explicitly mount verified Garmin media writable for GPX upload')
    options.add_argument('--unmount',action='store_true')
    args=parser.parse_args()
    if os.getuid()==0:
        print('Run as your normal phone user (no sudo before the script).',file=sys.stderr)
        return 2
    try:
        if args.mount or args.mount_rw:
            manual_mount(writable=args.mount_rw)
        elif args.unmount:
            manual_unmount()
        else:
            usb,found=select()
            print('Garmin block devices:',', '.join(str(v.node) for v in found))
            mounted=mounts(found)
            for m in mounted:
                print(f'{m.volume.node}: mounted at {m.root} ({"read-only" if m.readonly else "read-write; importer reads only"})')
            if not mounted:
                print('Not mounted.')
        return 0
    except (MassError,OSError,subprocess.SubprocessError) as exc:
        print(f'Garmin storage: {exc}',file=sys.stderr)
        return 1

if __name__=='__main__':
    sys.exit(main())
