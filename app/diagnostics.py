# SPDX-License-Identifier: GPL-3.0-or-later
"""Metadata-only import findings and explicit offline diagnostic JSON export."""
import datetime as dt
import json
import os
from pathlib import Path
import re
import tempfile
import time
import uuid
from collections import Counter
import fitarchive
import usb_jobs
from oecommon import database,get,put

# Valid file types outside recorded activity/health import.
EXPECTED={1:'device-info',2:'settings',3:'sport-profile',5:'workout-plan',
          6:'course',7:'schedule',8:'locations',11:'goals',37:'clubs',
          58:'device-log',65:'calendar',77:'schedule'}
MAX_DETAILS=1024
MAX_GROUPS=128

def category(issue):
    if issue.get('fit_integrity')!='valid' or issue.get('code') not in ('unsupported','course','workout'):
        return 'failed',issue.get('code','unreadable')
    t=issue.get('fit_type')
    if t in EXPECTED:return 'ignored',EXPECTED[t]
    if t==33 and 18 not in issue.get('fit_messages',[]) and set(issue.get('fit_messages',[]))&{143,144}:
        return 'ignored','multisport-profile'
    return 'unrecognized','unsupported'

class UniquePayloads:
    """Count accepted references and verified distinct content, never export hashes."""
    def __init__(self):
        self.items={}
        self.references=0
    def add(self,checksum,kind,added):
        self.references+=1
        old=self.items.get(checksum)
        self.items[checksum]=(kind,bool(added or (old and old[1])))
    def report(self):
        counts=dict(verified_references=self.references,unique_files=len(self.items),
                    duplicate_references=self.references-len(self.items))
        for kind in ('activity','snapshot','wellness','metrics','auxiliary','bpm'):
            label={'activity':'activities','snapshot':'snapshots'}.get(kind,kind)
            for state,added in (('added',True),('known',False)):
                counts['unique_'+label+'_'+state]=sum(k==kind and new==added for k,new in self.items.values())
        return counts

class Findings:
    """Exact counts across the scan, bounded per-file details for local display/export."""
    def __init__(self):
        self.items=[];self.archived=[];self.groups=Counter();self.states=Counter();self.layout_budget=512
    def record(self,issue):
        state,label=category(issue)
        self.states[state]+=1
        self._group(state,label,issue.get('fit_type',issue.get('catalog_type')))
        if len(self.items)<MAX_DETAILS:
            self.items.append(dict(issue,disposition=state,category=label))
        return state
    def _group(self,state,label,typ):
        key=(state,label,typ)
        if key not in self.groups and len(self.groups)>=MAX_GROUPS:
            key=(state,'other',None)
        self.groups[key]+=1
    def archive(self,data,row):
        self._group('archived',fitarchive.TYPES.get(row.get('fit_type'),'other'),row.get('fit_type'))
        self.states['archived']+=1
        if len(self.archived)<MAX_DETAILS:
            metadata=fitarchive.layouts(data) if self.layout_budget else dict(layouts=[],layouts_truncated=True)
            if len(metadata['layouts'])>self.layout_budget:
                metadata['layouts']=metadata['layouts'][:self.layout_budget];metadata['layouts_truncated']=True
            self.layout_budget-=len(metadata['layouts'])
            self.archived.append(dict(row,**metadata))
    def payload(self):
        return dict(issues=self.items,archived_candidates=self.archived,
                    issues_omitted=sum(self.states[k] for k in ('failed','ignored','unrecognized'))-len(self.items),
                    archived_omitted=self.states['archived']-len(self.archived),
                    issue_groups=[dict(disposition=s,category=c,fit_type=t,count=n)
                                  for (s,c,t),n in sorted(self.groups.items(),key=lambda x:(x[0][0],x[0][1],str(x[0][2])))],
                    ignored=self.states['ignored'],unrecognized=self.states['unrecognized'])

# A deliberately narrow export. Do not copy DB settings, device IDs, addresses,
# filenames, file timestamps, raw FITs, coordinates, measurements or arbitrary
# strings/paths from the phone. Known folder categories preserve scan context.
FOLDERS={x.casefold():x for x in ('Garmin','Activity','Activities','Summary','Archive','History','PendingHD','HSA','Monitor','Monitoring','Sleep','HRVStatus','Metrics','MltSport','Totals','Records','Device','Sports','Courses','FbtBackup','FbtPtdBackup','Goals','Location','Settings','Schedule','Calendar','Clubs','SCORCRDS','CHNGLOG')}
COUNTS=('added','skipped','failed','ignored','unrecognized','total','count','activities_added','activities_known',
        'snapshots_added','snapshots_known','wellness_added','wellness_known','bpm_added','bpm_known',
        'metrics_added','metrics_known','auxiliary_added','auxiliary_known','catalog_folder_count','activity_files',
        'wellness_files','snapshot_files','inspected_extra','inspection_limited','issues_omitted','archived_omitted',
        'activity_added','activity_known','snapshot_added','snapshot_known','wellness_added','wellness_known',
        'bpm_added','bpm_known','metrics_added','metrics_known','auxiliary_added','auxiliary_known')
COUNTS=COUNTS+tuple(UniquePayloads().report())
STATUS_KEYS=('stage','transport','code','error','dbus_error','connect_reason','connect_reply',
             'scan_state','scan_reason','scan_error','inspection_error','preferred_session','purpose','session','backend','helper_build',
             'registration_status','protocol_version','sync_ready_status','gdi_request_status','gdi_sync_status','file_types_status','file_types_count','directory_filter_status','file_types_bytes','file_types_parsed','file_types_remaining','file_types_decoded','sync_request_received','foreground_status')
# Avoid arbitrary D-Bus strings and vendor/user names even if they look like IDs.
SAFE_CODES=set(('activity-link activity-foreground activity-link-request activity-link-wait explore-connect explore-start explore-read explore-limit explore-not-supported explore-rejected explore-no-response announced active standard activity-test watch-initiated watch-sync-wait watch-sync-not-seen device-xml-read waiting-for-garmin device-info configuration sync-ready-request directory-filter-request scorecard change-log shutdown-report ulf-log kpi-log activity-check legacy gdi-first gdi-first-sync legacy-history no-activity-exposed file-types-request file-types-response gdi-sync-request ml-rx ml-tx auto MTP GVfs libmtp Mass-storage ready '
 'waiting offline done complete connecting importing reading health-only no-files no-files-imported '
 'bluetooth-error not-paired bluetooth-off unsupported-protocol missing-dependency helper-offline '
 'link-connect-failed link-connect-rejected link-connect-request link-lost link-timeout service-timeout '
 'link-properties-timeout bond-check bond-check-wait link-wait services-wait services-resolved '
 'subscribe subscribed registering directory-download file-download storage bad-transfer bad-size '
 'bad-directory authentication timeout busy-watch registration-rejected bad-crc file-not-ready '
 'file-not-readable file-not-found download-rejected file-encrypted size transfer damaged unreadable '
 'unsupported course workout invalid valid decode-error crc cut_short no_header after_the_end '
 'pending acknowledged existing unclassified le-connection-abort-by-local le-connection-abort-by-remote '
 'le-connection-failed br-connection-profile-unavailable br-connection-page-timeout '
 'connection-failed-to-establish connection-timed-out connection-refused connection-reset-by-peer '
 'local-connection-abort in-progress profile-unavailable host-down network-down host-unreachable '
 'authentication-failed authentication-rejected pin-or-key-missing no-system-agent not-authorized '
 'permission-denied io-error released failed recovery link-retry catalog-no-response '
 'fileaccess-not-advertised capability-no-response capability-rejected catalog-rejected catalog advertised partial history-connect history-catalog history-pull history-pipe fileaccess-capabilities '
 'disconnected scan-limit folder error mass-unreadable mass-mount-required unknown '
 'mass mtp queued running sync verify auto detecting mounting listing copying opening '
 'worker-exit no-result interrupted request-expired device-changed helper-outdated helper-offline '
 'mass-no-block mass-mount-failed mtp-no-device mtp-open-failed mtp-storage-failed missing-mtp direct-64bit '
 'OSError PermissionError FileNotFoundError RuntimeError ValueError OperationalError DatabaseError '
 'IntegrityError MemoryError OverflowError TypeError KeyError MassError MTPError').split())|{'Mass storage'}|set(EXPECTED.values())|set(fitarchive.TYPES.values())|{'multisport-profile','archived','ignored','unrecognized','other','activity','snapshot','wellness','metrics','auxiliary','bpm'}
def scalar(value):
    if value is None or type(value) in (int,bool):return value
    if isinstance(value,str):
        if value in SAFE_CODES:return value
        if re.fullmatch(r'org\.(?:bluez|freedesktop\.DBus)\.Error\.[A-Za-z]+',value):return value
        if re.fullmatch(r'0\.\d{1,3}\.\d{1,3}',value):return value
    return 'other'

def fields(row,keys):
    return {k:scalar(row[k]) for k in keys if k in row}

def folder_name(value):
    parts=str(value or '').replace('\\','/').split('/')
    for p in reversed(parts):
        if p.casefold() in FOLDERS:return FOLDERS[p.casefold()]
    return 'Other'

def item(row):
    out=fields(row,('fit_type','fit_bytes','fit_integrity','fit_message_count','catalog_type','session','code','kind','known','disposition','category','layouts_truncated'))
    if 'folder' in row:out['folder']=folder_name(row['folder'])
    ids=row.get('fit_messages',[])
    if isinstance(ids,list):out['fit_messages']=[n for n in ids[:128] if type(n)==int and 0<=n<=65535]
    if 'layouts' in row:
        out['layouts']=[]
        for d in row['layouts'][:fitarchive.MAX_LAYOUTS]:
            obj=fields(d,('message','big_endian'))
            for k in ('fields','developer_fields'):
                obj[k]=[f for f in d.get(k,[])[:fitarchive.MAX_FIELDS] if isinstance(f,list) and len(f)==3 and all(type(n)==int and 0<=n<=255 for n in f)]
            out['layouts'].append(obj)
    return out

TYPE_NAMES={(128,38):'scorecard',(128,41):'change-log',(255,245):'shutdown-report',(255,247):'ulf-log',(255,248):'kpi-log'}
DIAGNOSTIC_LABELS={(255,245):'ErrorShutdownReports',(255,247):'ULFLogs',(255,248):'KPI'}
def descriptor_report(row):
    out=fields(row,('file_types_status','file_types_count','file_types_bytes','file_types_parsed','file_types_remaining','file_types_decoded'))
    out['file_type_entries']=[]
    for d in row.get('file_type_entries',[])[:64]:
        if not isinstance(d,dict):continue
        fields_only={k:d[k] for k in ('type','subtype','label_length') if type(d.get(k)) is int and 0<=d[k]<=255}
        pair=(fields_only.get('type'),fields_only.get('subtype'))
        label=d.get('label')
        if label in ('GPX','FIT','Activity','Course','Workout','Monitoring') or (pair[0]==128 and label==f'FIT_TYPE_{pair[1]}') or (pair in DIAGNOSTIC_LABELS and label==DIAGNOSTIC_LABELS[pair]):
            fields_only['label']=label
        if pair in TYPE_NAMES:fields_only['category']=TYPE_NAMES[pair]
        out['file_type_entries'].append(fields_only)
    return out

def signal_report(row):
    return [dict(fields(s,('session','sync_signal_decoded','sync_signal_type','sync_signal_size','sync_activity_requested','sync_summary_requested')),
                 sync_signal_bits=[n for n in s.get('sync_signal_bits',[])[:64] if type(n) is int and 0<=n<64])
            for s in row.get('sync_signals',[])[:48] if isinstance(s,dict)]

def xml_report(row):
    if not isinstance(row,dict):return {}
    out=fields(row,('status','activity_declared','summary_declared','fitness_history_declared'))
    allowed={'Activity','ActivitySummary','FitnessHistory','ACTIVITY_GCPD'}|{f'FIT_TYPE_{n}' for n in range(256)}
    out['data_types']=[n for n in row.get('data_types',[])[:256] if isinstance(n,str) and n in allowed]
    out['folders']=[n for n in row.get('folders',[])[:32] if isinstance(n,str) and n in ('Activity','Activities','Summary','History','Monitor','Metrics','SCORCRDS','CHNGLOG')]
    return out

def report_sync(row):
    if not isinstance(row,dict):return {}
    out=fields(row,COUNTS+STATUS_KEYS+('finished','recovery_scan','catalog_read','dual_catalog','health_only','recovery',
                                     'link_connected','services_resolved','scan_target_seen','connection_elapsed','link_retries','recent_activities','older_activities','activity_time_unknown'))
    for key in ('issues','archived_candidates','activity_candidates'):
        out[key]=[item(d) for d in row.get(key,[])[:MAX_DETAILS] if isinstance(d,dict)]
    out['issue_groups']=[fields(d,('disposition','category','fit_type','count')) for d in row.get('issue_groups',[])[:MAX_GROUPS+4]]
    out['file_catalog']=[dict(fields(d,COUNTS),folder=folder_name(d.get('folder'))) for d in row.get('file_catalog',[])[:512]]
    out['catalog_types']=[fields(d,('subtype','available','selected','added','known','failed','ignored','unrecognized')) for d in row.get('catalog_types',[])[:256]]
    out.update(descriptor_report(row))
    out['sync_signals']=signal_report(row)
    out['device_xml']=xml_report(row.get('device_xml',{})) if row.get('device_xml') else {}
    # Maximum entry count in any view, not an additive count of duplicate catalogs.
    observed={}
    advertised=set()
    for entry in [row]+row.get('catalog_attempts',[])[:32]:
        for d in descriptor_report(entry)['file_type_entries']:
            if 'type' in d and 'subtype' in d:advertised.add((d['type'],d['subtype']))
        for t in entry.get('types',[])[:64]:
            if all(type(t.get(k)) is int for k in ('type','subtype','count')):
                pair=(t['type'],t['subtype'])
                if all(0<=n<=255 for n in pair):observed[pair]=max(observed.get(pair,0),min(100000,max(0,t['count'])))
    out['remaining_type_evidence']=[dict(type=t,subtype=s,category=label,advertised=(t,s) in advertised,
                                         max_catalog_entries=observed.get((t,s),0),catalog_read=bool(row.get('catalog_read')))
                                    for (t,s),label in sorted(TYPE_NAMES.items())]
    for key in ('received_message_ids','unsupported_message_ids'):
        out[key]=[n for n in row.get(key,[])[:64] if type(n) is int and 0<=n<=65535]
    out['catalog_attempts']=[]
    for a in row.get('catalog_attempts',[])[:32]:
        x=fields(a,('session','purpose','connection_mode','filter','status','bytes','records','reserved','entries','fit','supported','activity_entries','type_count','activities_added','activities_known','advertised_count','advertised_status','error','inspection_error','transport','protocol','sync_signaled','gdi_status'))
        x['types']=[fields(t,('type','subtype','count')) for t in a.get('types',[])[:64]]
        x.update(descriptor_report(a))
        x['sync_signals']=signal_report(a)
        out['catalog_attempts'].append(x)
    out['connection_attempts']=[fields(d,('session','attempt','stage','error','connect_reason','connect_reply','dbus_error','scan_state','link_connected','services_resolved','mode')) for d in row.get('connection_attempts',[])[:8]]
    return out

def history_report(row):
    if not isinstance(row,dict):return {}
    out=fields(row,COUNTS+STATUS_KEYS+('status','started','finished','modern_protocol','connection_ready','capability_status','catalog_items',
                                      'activity_candidates','unknown_items','limited','pages','last_file_error'))
    out['views']=[fields(v,('subtype','items','pages','complete','status')) for v in row.get('views',[])[:4] if isinstance(v,dict)]
    out['catalog_types']=[fields(v,('subtype','count')) for v in row.get('catalog_types',[])[:64] if isinstance(v,dict)]
    out['activity_candidates_details']=[item(v) for v in row.get('activity_candidates_details',[])[:24] if isinstance(v,dict)]
    return out

def activity_link_report(row):
    out=report_sync(row)
    out['announcement_counts']=fields(row.get('announcement_counts',{}),('received','candidates','invalid','other','limited'))
    return out

def explore_report(row):
    out=fields(row,STATUS_KEYS+('status','started','finished','activities_added','activities_known','failed','explore_start_status','explore_finish_status'))
    out['explore_counts']=fields(row.get('explore_counts',{}),('digests','references','other','deleted','invalid','limited','activity_references','pages','failed','complete_lines','unsupported_methods'))
    out['explore_methods']=[fields(v,('method','count')) for v in row.get('explore_methods',[])[:34] if isinstance(v,dict)]
    return out

def snapshot(db):
    return dict(schema=5,app_version='0.43.0',exported_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                privacy='Structural metadata only; excludes filenames, identifiers, path names, FIT sample times and values.',
                usb=report_sync(get(db,'last',{})),bluetooth=report_sync(get(db,'ble_last',{})),
                usb_live=fields(get(db,'live',{}),STATUS_KEYS+('phase','error_class','errno','exit_code')),
                usb_attempt=fields(usb_jobs.status(db),('mode','code','error','requested','started','finished','finished_import','transport','helper_build','phase','backend','count','total','added','error_class','errno','exit_code')),
                bluetooth_live=fields(get(db,'ble_live',{}),STATUS_KEYS+('link_connected','services_resolved')),
                bluetooth_activity_link=activity_link_report(get(db,'ble_activity_link_last',{})),
                bluetooth_explore=explore_report(get(db,'ble_explore_last',{})),
                bluetooth_activity_test=report_sync(get(db,'ble_activity_test_last',{})),
                bluetooth_legacy_history=report_sync(get(db,'ble_legacy_history_last',{})),
                bluetooth_history=history_report(get(db,'ble_history_last',{})),
                fileaccess_probe=fields(get(db,'ble_probe_last',{}),STATUS_KEYS+('status','finished','catalog_items','activity_candidates','unknown_items','more_pages','catalog_status')))

def status(db,now=None):
    now=time.time() if now is None else now
    last=get(db,'diagnostics_last',{})
    online=0<=now-get(db,'pdf_heartbeat',0)<30
    if last.get('code') in ('queued','running') and not 0<=now-last.get('requested',0)<180:
        last=dict(last,code='error',error='expired')
    return dict(last,online=online)

def request(root):
    with database(root) as db:
        db.execute('BEGIN IMMEDIATE')
        state=status(db)
        if not state['online']:return dict(ok=False,error='offline')
        if state.get('code') in ('queued','running'):return dict(ok=False,error='busy')
        job=dict(id=uuid.uuid4().hex,requested=time.time(),code='queued')
        put(db,'diagnostics_request',job);put(db,'diagnostics_last',job)
        return dict(ok=True,**job)

def reset(root):
    with database(root) as db:
        db.execute('BEGIN IMMEDIATE')
        last=get(db,'diagnostics_last',{})
        if last.get('code') in ('queued','running'):
            put(db,'diagnostics_last',dict(last,code='error',error='interrupted'))
        put(db,'diagnostics_request',None)

def publish(downloads,report):
    downloads=Path(downloads)
    target=downloads/'openExpress-UT'/'Diagnostics'
    for folder in (downloads,downloads/'openExpress-UT',target):
        if folder.is_symlink():raise ValueError('invalid directory')
        folder.mkdir(mode=0o700,exist_ok=True)
        if not folder.is_dir() or folder.is_symlink():raise ValueError('invalid directory')
    raw=(json.dumps(report,indent=2,ensure_ascii=True,allow_nan=False)+'\n').encode()
    if len(raw)>8*1024**2:raise ValueError('report too large')
    stem='openExpress-diagnostics-'+dt.datetime.now().strftime('%Y%m%d-%H%M%S')
    with tempfile.NamedTemporaryFile(dir=target,prefix='.diagnostics-') as tmp:
        tmp.write(raw);tmp.flush();os.fsync(tmp.fileno())
        for n in range(1,1000):
            dest=target/(stem+('' if n==1 else f'-{n}')+'.json')
            try:os.link(tmp.name,dest)
            except FileExistsError:continue
            return str(dest.relative_to(downloads))
    raise OSError('too many files')

def process(root,downloads):
    with database(root) as db:
        db.execute('BEGIN IMMEDIATE')
        job=get(db,'diagnostics_request')
        if not job:return None
        put(db,'diagnostics_request',None)
        last=status(db)
        if job.get('id')!=last.get('id') or last.get('code')!='queued':
            if job.get('id')==last.get('id'):put(db,'diagnostics_last',dict(last,code='error',error='expired'))
            return None
        put(db,'diagnostics_last',dict(job,code='running'))
    result=dict(job)
    try:
        # Keep the snapshot transaction short and write outside the DB lock.
        with database(root) as db:
            report=snapshot(db)
        result.update(code='done',file=publish(downloads,report))
    except Exception as exc:
        result.update(code='error',error='write' if isinstance(exc,OSError) else 'generate')
    with database(root) as db:
        db.execute('BEGIN IMMEDIATE')
        if get(db,'diagnostics_last',{}).get('id')==job['id']:put(db,'diagnostics_last',result)
    return result
