import os,sys,tempfile
from pathlib import Path
sys.path.insert(0,'helper')
import watch as w
with tempfile.TemporaryDirectory() as tmp:
    os.environ['XDG_RUNTIME_DIR']=tmp
    w.DATA=Path(tmp)/'private'
    w.INBOX=w.DATA/'inbox'
    w.INBOX.mkdir(parents=True)
    base=Path(tmp)/'gvfs/mtp:host=%5Busb%3A001%2C002%5D/Internal Storage/Garmin/ACTIVITY'
    base.mkdir(parents=True)
    data=Path('sample.fit').read_bytes()
    (base/'walk.FIT').write_bytes(data)
    (base/'bad.fit').write_bytes(data[:14])
    (base/'ignore.txt').write_bytes(data)
    pending=base/'PENDINGhd';pending.mkdir()
    (pending/'saved.fit').write_bytes(data)
    other=base/'Other';other.mkdir();(other/'not-scanned.fit').write_bytes(data)
    groups=list(w.mounted(1,2))
    assert len(groups)==2 and groups[1][0].name=='saved.fit' and 'pendinghd' in groups[1][0].store.casefold()
    assert not list(w.mounted(1,3))
    assert w.ingest(w.mounted(1,2),w.copy_file)==(1,1)
    assert w.ingest(w.mounted(1,2),w.copy_file)==(0,1)
    assert len(list(w.INBOX.iterdir()))==1
    assert (base/'walk.FIT').read_bytes()==data
    assert w.ingest([[w.Entry('../../evil.fit',100,base/'walk.FIT')]],w.copy_file)==(0,1)
    assert not (Path(tmp)/'evil.fit').exists()
    if os.getenv('MOCK_MTP'):
        with w.connect(1,2) as (groups,fetch):
            assert w.ingest(groups,fetch)==(0,0)

# Exercise direct MTP listing without needing libmtp or a physical watch.
from direct import mtp_groups
folders={10:[('Activity',20,0,0,0)],20:[('PendingHD',30,0,0,0),('Other',40,0,0,0)],30:[('walk.fit',100,47,1,1)]}
calls=[]
def children(sid,parent):
    calls.append(parent)
    return folders[parent]
groups=list(mtp_groups(children,1,10))
assert calls==[10,20,30] and len(groups)==2 and groups[1][0].ref==100
assert groups[1][0].store.endswith('/PendingHD')
