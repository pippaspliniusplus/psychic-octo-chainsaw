import sys, tempfile, struct
from pathlib import Path
sys.path.insert(0,"app")
import fit, mobile
pack = struct.pack
payload = bytes([64,0,0,18,0,4,2,4,134,8,4,134,9,4,134,22,2,132,0])+pack("<IIIH",1100000000,1800000,500000,83)
header = pack("<BBHI4s",12,16,100,len(payload),b".FIT")
sample = header+payload+pack("<H",fit.crc16(header+payload))
Path("sample.fit").write_bytes(sample)
with tempfile.TemporaryDirectory() as tmp:
    mobile.INBOX=Path(tmp)/"inbox"
    g=Path(tmp)/"GARMIN"
    a=g/"Activity"
    a.mkdir(parents=True)
    (g/"GarminDevice.xml").write_text('<Device xmlns="http://www.garmin.com/xmlschemas/GarminDevice/v2"><Model><Description>Test</Description><SoftwareVersion>321</SoftwareVersion></Model></Device>')
    (a/"run.FIT").write_bytes(sample)
    (a/"copy.fit").write_bytes(sample)
    (a/"bad.fit").write_bytes(b"bad")
    out=mobile.scan(tmp)
    print(out)
    assert len(out["rows"])==1 and "3.21" in out["status"] and "bad.fit" in out["status"]
    assert out["rows"][0]["detail"]=="5.00 km   0:30:00   ↑ 83 m"
    (mobile.INBOX/"test.fit").write_bytes(sample)
    assert mobile.scan()["rows"][0]["file"]=="test.fit"
