"""Parser for GARMIN/GarminDevice.xml (device capabilities and paths)."""

from __future__ import annotations

import posixpath
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

NS = "{http://www.garmin.com/xmlschemas/GarminDevice/v2}"

OUTPUT = "OutputFromUnit"
INPUT = "InputToUnit"
BOTH = "InputOutput"


@dataclass(frozen=True)
class DeviceFile:
    """One <File> entry of a <DataType>: where and which files of that type are on the device."""

    datatype: str
    direction: str
    path: str
    basename: str = ""
    extension: str = ""

    @property
    def readable(self) -> bool:
        return self.direction in (OUTPUT, BOTH)

    @property
    def writable(self) -> bool:
        return self.direction in (INPUT, BOTH)

    def matches(self, device_path: str) -> bool:
        """Whether a file (path relative to the storage root) belongs to this entry.

        Case-insensitive comparison, as in Garmin Express; files in
        subdirectories count too.
        """
        p = device_path.casefold().strip("/")
        base = self.path.casefold().strip("/")
        if base and not p.startswith(base + "/"):
            return False
        name = posixpath.basename(p)
        stem, _, ext = name.rpartition(".")
        if not stem:
            stem, ext = ext, ""
        if self.extension and ext != self.extension.casefold():
            return False
        # Two separate checks read more clearly than one combined return.
        if self.basename and stem != self.basename.casefold():  # noqa: SIM103
            return False
        return True


@dataclass(frozen=True)
class UpdateFile:
    part_number: str
    version: str
    path: str
    filename: str


@dataclass
class GarminDevice:
    unit_id: int
    part_number: str
    software_version: int
    description: str
    files: list[DeviceFile] = field(default_factory=list)
    update_files: list[UpdateFile] = field(default_factory=list)
    iq_max_apps: int | None = None
    iq_app_space: int | None = None
    raw: bytes = b""

    @property
    def software_version_str(self) -> str:
        return f"{self.software_version // 100}.{self.software_version % 100:02d}"

    def datatypes(self) -> list[str]:
        seen: dict[str, None] = {}
        for f in self.files:
            seen.setdefault(f.datatype)
        return list(seen)

    def sources(self, datatype: str) -> list[DeviceFile]:
        return [f for f in self.files if f.datatype == datatype and f.readable]

    def targets(self, datatype: str) -> list[DeviceFile]:
        return [f for f in self.files if f.datatype == datatype and f.writable]


def _text(el: ET.Element | None, tag: str, default: str = "") -> str:
    if el is None:
        return default
    child = el.find(NS + tag)
    return child.text.strip() if child is not None and child.text else default


def _component_version(major: str, minor: str) -> str:
    """A component's version as Garmin's update server writes it ("2.04"): some devices write
    the minor part without its zero ("4"), others with it ("04"). Anything that is no number
    stays as written."""
    return f"{major}.{int(minor):02d}" if minor.isdecimal() else f"{major}.{minor}"


def parse(data: bytes) -> GarminDevice:
    root = ET.fromstring(data)
    model = root.find(NS + "Model")
    dev = GarminDevice(
        unit_id=int(_text(root, "Id", "0")),
        part_number=_text(model, "PartNumber"),
        software_version=int(_text(model, "SoftwareVersion", "0") or 0),
        description=_text(model, "Description"),
        raw=data,
    )
    msm = root.find(NS + "MassStorageMode")
    if msm is not None:
        for dt in msm.findall(NS + "DataType"):
            name = _text(dt, "Name")
            for f in dt.findall(NS + "File"):
                loc = f.find(NS + "Location")
                dev.files.append(
                    DeviceFile(
                        datatype=name,
                        direction=_text(f, "TransferDirection"),
                        path=_text(loc, "Path"),
                        basename=_text(loc, "BaseName"),
                        extension=_text(loc, "FileExtension"),
                    )
                )
        for uf in msm.findall(NS + "UpdateFile"):
            ver = uf.find(NS + "Version")
            dev.update_files.append(
                UpdateFile(
                    part_number=_text(uf, "PartNumber"),
                    version=_component_version(_text(ver, "Major"), _text(ver, "Minor")),
                    path=_text(uf, "Path"),
                    filename=_text(uf, "FileName"),
                )
            )
    for el in root.iter():
        if el.tag.endswith("}IQAppExt"):
            for child in el:
                if child.tag.endswith("}MaxApps") and child.text:
                    dev.iq_max_apps = int(child.text)
                elif child.tag.endswith("}AppSpace") and child.text:
                    dev.iq_app_space = int(child.text)
    return dev



def capability_summary(data):
    """Bounded, redacted GarminDevice XML capabilities; not proof of file availability."""
    import re
    import xml.etree.ElementTree as ET
    if not isinstance(data,bytes) or not 0<len(data)<=512*1024:raise ValueError('invalid')
    try:
        raw=data.decode('utf-8-sig')
        if '<!DOCTYPE' in raw.upper() or '<!ENTITY' in raw.upper():raise ValueError('invalid')
        root=ET.fromstring(raw)
    except (UnicodeError,ET.ParseError) as exc:raise ValueError('invalid') from exc
    def tag(e):return e.tag.rsplit('}',1)[-1]
    if tag(root)!='Device':raise ValueError('invalid')
    names=set();folders=set();count=0
    known={'fitnesshistory':'FitnessHistory','activity_gcpd':'ACTIVITY_GCPD',
           'activity':'Activity','activitysummary':'ActivitySummary'}
    paths={'activity':'Activity','activities':'Activities','summary':'Summary',
           'history':'History','monitor':'Monitor','metrics':'Metrics','scorcrds':'SCORCRDS','chnglog':'CHNGLOG'}
    for node in root.iter():
        count+=1
        if count>12000:raise ValueError('invalid')
        if tag(node)!='DataType':continue
        for child in node:
            if tag(child)=='Name':
                name=(child.text or '').strip()
                match=re.fullmatch(r'FIT_TYPE_(\d{1,3})',name,re.I)
                if match and int(match[1])<=255:names.add('FIT_TYPE_'+str(int(match[1])))
                elif name.casefold() in known:names.add(known[name.casefold()])
        for location in node.iter():
            if tag(location)=='Path':
                for part in (location.text or '').replace(chr(92),'/').split('/'):
                    if part.casefold() in paths:folders.add(paths[part.casefold()])
    return dict(status='valid',data_types=sorted(names),folders=sorted(folders),
                activity_declared=bool(names & {'Activity','FIT_TYPE_4','ACTIVITY_GCPD','FitnessHistory'}),
                summary_declared=bool(names & {'ActivitySummary','FIT_TYPE_20','FIT_TYPE_33'}),
                fitness_history_declared='FitnessHistory' in names)
