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
        'solar_added','solar_known','solar_available','solar_selected','solar_remaining','wellness_files','snapshot_files','inspected_extra','inspection_limited','issues_omitted','archived_omitted',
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
    out=fields(row,COUNTS+STATUS_KEYS+('finished','recovery_scan','catalog_read','dual_catalog','health_only','recovery','solar_complete',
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

EXPLORE_COUNTS=('digests','references','other','deleted','invalid','limited','activity_references','pages','failed','complete_lines','unsupported_methods',
                'duplicate_references','attempted','remaining','pending_retry','bytes_received','retry_candidates','cached_activities','cached_snapshots',
                'snapshots','sport_candidates','activities_added','activities_known','short_point_span',
                'mixed_responses','fallback_lines','fallback_recovered','protocol_anomalies','anomalies_omitted','late_retries','track_replies','track_snapshots','track_derived_activities','track_unconfirmed','track_probe_lines','track_probe_deferred','track_probe_recovered')
EXPLORE_ANOMALIES=frozenset((
    'unexpected-response','malformed-response','missing-status','unexpected-status','missing-uuid',
    'invalid-uuid-length','late-response','uuid-mismatch','missing-line-type','line-type-mismatch',
    'summary-unavailable','missing-line','requested-part-missing','conflicting-sport','snapshot-more',
    'more-without-points','point-offset-mismatch','invalid-next-offset','unexpected-point-page',
    'malformed-part','points-first-response','remote-sport-unavailable','remote-statistics-unavailable',
    'remote-points-unavailable','missing-sport','invalid-sport','missing-timer','invalid-timer','invalid-timestamps','activity-returned-track','line-type-changed','track-insufficient-evidence','track-probe-response'))
EXPLORE_REASONS=frozenset(('invalid-reference','remote-sport-unavailable','remote-statistics-unavailable','remote-points-unavailable',
                          'missing-sport','invalid-sport','health-snapshot','missing-statistics','missing-points','missing-timer','invalid-timer',
                          'missing-timestamps','invalid-timestamps','line-page-limit','timer-span-mismatch','fit-encoding','fit-validation','storage-error',
                          'summary-added','summary-known','interrupted'))|EXPLORE_ANOMALIES
EXPLORE_STOPS=frozenset(('running','peer-finished','peer-failed','deadline','batch-limit','page-limit','byte-limit','interrupted',
                        'explore-not-supported','explore-rejected','explore-no-response','error','partial','complete'))

def explore_report(row):
    out=fields(row,STATUS_KEYS+('status','started','finished','activities_added','activities_known','failed','explore_start_status','explore_finish_status','recheck'))
    counts=row.get('explore_counts',{})
    out['explore_counts']={k:counts[k] for k in EXPLORE_COUNTS if type(counts.get(k)) is int and counts[k]>=0}
    out['explore_methods']=[fields(v,('method','count')) for v in row.get('explore_methods',[])[:34] if isinstance(v,dict) and type(v.get('method')) is int and 0<=v['method']<=33 and type(v.get('count')) is int]
    for key,label,allowed,limit in (('explore_reasons','reason',EXPLORE_REASONS,64),('explore_parts','part',{'sport','statistics','points','summary'},4),('explore_fields','field',{'sport','sub_sport','timer','elapsed','distance','ascent','descent','avg_speed','calories','avg_hr','avg_cadence','timestamps'},12)):
        out[key]=[{label:v[label],'count':v['count']} for v in row.get(key,[])[:limit] if isinstance(v,dict) and isinstance(v.get(label),str) and v.get(label) in allowed and type(v.get('count')) is int and v['count']>=0]
    out['explore_sports']=[{'sport':v['sport'],'count':v['count']} for v in row.get('explore_sports',[])[:255] if isinstance(v,dict) and type(v.get('sport')) is int and 0<=v['sport']<255 and type(v.get('count')) is int and v['count']>=0]
    out['explore_subsports']=[{'sport':v['sport'],'sub_sport':v['sub_sport'],'count':v['count']} for v in row.get('explore_subsports',[])[:256] if isinstance(v,dict) and all(type(v.get(k)) is int and 0<=v[k]<255 for k in ('sport','sub_sport')) and type(v.get('count')) is int and v['count']>=0]
    # Explicitly rebuild bounded response shapes. No arbitrary strings, raw
    # protobuf bytes, identifiers, private version stamps or sample values.
    out['explore_anomalies']=[]
    for event in row.get('explore_anomalies',[])[:32]:
        if not isinstance(event,dict) or not isinstance(event.get('reason'),str) or event['reason'] not in EXPLORE_ANOMALIES:continue
        item={'reason':event['reason']}
        for key in ('status','line_type'):
            if type(event.get(key)) is int and -2<=event[key]<=255:item[key]=event[key]
        if type(event.get('requested')) is int and event['requested'] in (0,1,2,4,16):item['requested']=event['requested']
        if isinstance(event.get('uuid_relation'),str) and event['uuid_relation'] in ('absent','match','previous','other'):item['uuid_relation']=event['uuid_relation']
        for key in ('fallback','line_present','next_offset','next_offset_forward','point_offset','point_offset_matches'):
            if type(event.get(key)) is bool:item[key]=event[key]
        for key,limit in (('uuid_length',256),('response_bytes',512*1024),('line_bytes',512*1024)):
            if type(event.get(key)) is int and 0<=event[key]<=limit:item[key]=event[key]
        for key,allowed in (('parts',(1,2,4,16)),('digest_stamps',(4,5,7,8))):
            if isinstance(event.get(key),list):item[key]=[n for n in event[key][:4] if type(n) is int and n in allowed]
        for key in ('envelope_layout','line_layout'):
            if isinstance(event.get(key),list):
                item[key]=[pair for pair in event[key][:32] if isinstance(pair,list) and len(pair)==2 and all(type(n) is int for n in pair) and 1<=pair[0]<=255 and pair[1] in (0,1,2,5)]
        if isinstance(event.get('part_layouts'),list):
            item['part_layouts']=[]
            for part in event['part_layouts'][:4]:
                if not isinstance(part,dict) or type(part.get('part')) is not int or part['part'] not in (1,2,4,16) or type(part.get('bytes')) is not int or not 0<=part['bytes']<=512*1024:continue
                layout=part.get('layout',[])
                if not isinstance(layout,list):layout=[]
                item['part_layouts'].append(dict(part=part['part'],bytes=part['bytes'],layout=[pair for pair in layout[:32] if isinstance(pair,list) and len(pair)==2 and all(type(n) is int for n in pair) and 1<=pair[0]<=255 and pair[1] in (0,1,2,5)]))
        out['explore_anomalies'].append(item)
    if row.get('explore_stop') in EXPLORE_STOPS:out['explore_stop']=row['explore_stop']
    return out

def weather_test_report(row):
    """Bounded, identity-free per-test outcomes and protocol event times."""
    if not isinstance(row,dict):return {}
    states=('queued','running','acknowledged','failed','cancelled')
    if row.get('result') not in states or type(row.get('requested_utc_ms')) is not int or not 0<row['requested_utc_ms']<=4102444800000:return {}
    out={'result':row['result'],'requested_utc_ms':row['requested_utc_ms']}
    choices=dict(phase=('queued','connecting','activation','sync-ready','source','location','location-settle','fit','finished'),
                 location=('pending','sent','acknowledged','rejected','timeout','unsupported','unavailable'),
                 fit=('pending','sending','acknowledged','rejected','timeout','source-changed','disabled'),
                 reason=('settings-changed','link-closed','link-lost','helper-restarted','queue-timeout','test-timeout','activation-failed','sync-ready-rejected','rejected','timeout','source-changed','disabled'))
    choices['last_phase']=choices['phase']
    for key in ('automatic_fit','forecast_dates','proactive_location'):
        if type(row.get(key)) is bool:out[key]=row[key]
    for key,allowed in choices.items():
        if row.get(key) in allowed:out[key]=row[key]
    for key in ('started_utc_ms','finished_utc_ms','activation_sent_utc_ms','activation_ack_utc_ms','sync_ready_ack_utc_ms',
                'source_valid_utc_ms','location_sent_utc_ms','location_ack_utc_ms','location_settled_utc_ms','fit_request_utc_ms','definition_sent_utc_ms','definition_ack_utc_ms',
                'first_data_sent_utc_ms','last_data_ack_utc_ms','fit_complete_utc_ms'):
        v=row.get(key)
        if type(v) is int and out['requested_utc_ms']<=v<=4102444800000:out[key]=v
    for key in ('session','weather_definitions_sent','weather_definition_acks','weather_data_sent','weather_data_acks',
                'weather_current_records','weather_hourly_records','weather_daily_records'):
        v=row.get(key)
        if type(v) is int and 0<=v<=1000000000:out[key]=v
    return out

def companion_report(row):
    # Rebuild a strictly allowlisted structural report. Music titles,
    # player identity, local/remote device IDs and raw messages never export.
    if not isinstance(row,dict):return {}
    result={}
    test=weather_test_report(row.get('weather_test'))
    if test:result['weather_test']=test
    if row.get('state') in ('disabled','paused','paused-for-sync','connecting','connected','disconnected','waiting-device','retry-wait'):result['state']=row['state']
    if row.get('error') in ('media-bus-unavailable','link-lost','link-timeout','service-timeout','timeout','authentication','unsupported-protocol','busy-watch','registration-rejected','bad-frame','bad-transfer','bluetooth-error'):result['error']=row['error']
    if row.get('last_error') in ('media-bus-unavailable','link-lost','link-timeout','service-timeout','timeout','authentication','unsupported-protocol','busy-watch','registration-rejected','bad-frame','bad-transfer','bluetooth-error'):result['last_error']=row['last_error']
    for k in ('music_resume_enabled','sms_resume_enabled','sms_signal_listening','call_lifecycle_busy','music_enabled','music_peer','player_available','duration_available','position_available','position_advancing','position_nanoseconds','position_unit_pending','calls_enabled','call_backend_available','call_peer','call_subscribed','call_ringing','call_signal_listening','weather_enabled','weather_peer','weather_source_available','weather_peer_capabilities_known','weather_peer_legacy','weather_peer_ciq_http','weather_peer_raw_http','weather_peer_oauth','weather_peer_oauth2','weather_peer_generic_credentials','weather_peer_feature_exchange','weather_peer_connect_server','weather_peer_location_update','weather_peer_location_provider','weather_peer_time_request','weather_request_only','weather_fit_forecast_dates','weather_proactive_location'):
        if type(row.get(k)) is bool:result[k]=row[k]
    for k in ('notifications_enabled','sms_fallback_enabled','notification_subscribed','notification_transport_failed','findphone_enabled','findphone_peer','findphone_audio_available'):
        if type(row.get(k)) is bool:result[k]=row[k]
    if row.get('findphone_state') in ('idle','playing','cancelled','timeout','interrupted','audio-error','completed'):result['findphone_state']=row['findphone_state']
    for k in ('findphone_requests','findphone_cancels','findphone_started','findphone_invalid','findphone_refused','findphone_duplicates','findphone_audio_errors','findphone_interrupted','findphone_timeouts','findphone_completed'):
        if type(row.get(k)) is int and 0<=row[k]<=1000000000:result[k]=row[k]
    if row.get('notification_sms_listener_state') in ('disabled','listening','unavailable','registration-failed'):result['notification_sms_listener_state']=row['notification_sms_listener_state']
    if row.get('notification_source') in ('ayatana','canonical','lomiri'):result['notification_source']=row['notification_source']
    if row.get('notification_source_state') in ('disabled','waiting-subscription','waiting-source','available','unavailable','permission-denied','timeout','invalid-menu','backend-error','stale','subscription-ended'):
        result['notification_source_state']=row['notification_source_state']
    for k in ('notification_inventory_checks','notification_inventory_success','notification_inventory_errors',
              'notification_updates_added','notification_updates_modified','notification_updates_removed',
              'notification_update_acks','notification_update_errors','notification_update_ambiguous',
              'notification_attribute_requests','notification_attribute_responses','notification_attribute_errors',
              'notification_data_acks','notification_data_errors','notification_data_timeouts',
              'notification_actions_refused','notification_deferred_calls','notification_subscription_requests',
              'notification_cleanup_updates','notification_token_collisions',
              'notification_phone_count','notification_source_items','notification_mirrored_count','notification_omitted_count',
              'notification_calendar_count','notification_sms_menu_count','notification_sms_fallback_count',
              'notification_foreground_updates','notification_background_updates','notification_calendar_updates',
              'notification_sms_signals','notification_sms_malformed','notification_sms_menu_matches',
              'notification_sms_fallback_added','notification_sms_expired','notification_sms_queue_dropped',
              'notification_sms_listener_errors'):
        if type(row.get(k)) is int and 0<=row[k]<=1000000000:result[k]=row[k]
    if row.get('call_backend_issue') in ('permission-denied','service-unavailable','timeout','no-voice-manager','dbus-unavailable','backend-error'):
        result['call_backend_issue']=row['call_backend_issue']
    if row.get('weather_source_issue') in ('cache-missing','settings-missing','current-location-disabled','cache-unreadable','cache-format','cache-stale','location-mismatch','weather-unavailable'):
        result['weather_source_issue']=row['weather_source_issue']
    if row.get('weather_transfer_state') in ('waiting-peer','waiting-source','waiting-cache','request-queued','activating','activation-failed','waiting-request','sending','acknowledged','rejected','timeout','source-changed','disabled'):
        result['weather_transfer_state']=row['weather_transfer_state']
    if row.get('last_disconnect_weather_phase') in ('waiting-peer','waiting-source','waiting-cache','request-queued','activating','activation-failed','waiting-request','sending','acknowledged','rejected','timeout','source-changed','disabled'):
        result['last_disconnect_weather_phase']=row['last_disconnect_weather_phase']
    for key in ('connected_seconds','last_session_seconds','longest_session_seconds','link_failures','intentional_disconnects'):
        if type(row.get(key)) is int and 0<=row[key]<=1000000000:result[key]=row[key]
    if row.get('weather_auth_state') in ('not-observed','credentials-capability-query','credentials-requested','http-auth-requested'):
        result['weather_auth_state']=row['weather_auth_state']
    if row.get('weather_activation_state') in ('not-sent','waiting','acknowledged','rejected','unexpected-reply','extended-reply','timeout','disabled'):
        result['weather_activation_state']=row['weather_activation_state']
    if row.get('weather_activation_reply') in ('ack','nak','unsupported','decode-error','crc-error','length-error','unknown-status','unexpected-format'):
        result['weather_activation_reply']=row['weather_activation_reply']
    if row.get('weather_activation_reply_shape') in ('reference-only','generic','extended-4','extended-5','extended-6-plus'):
        result['weather_activation_reply_shape']=row['weather_activation_reply_shape']
    if row.get('weather_sync_ready_state') in ('not-observed','acknowledged','rejected'):
        result['weather_sync_ready_state']=row['weather_sync_ready_state']
    weather_keys=('weather_cache_checks','weather_cache_valid','weather_cache_unavailable','weather_requests_refused','weather_requests_received','weather_unmatched_acks','weather_definition_errors','weather_data_errors','weather_definition_acks','weather_data_acks','weather_transfers_completed','weather_transfers_failed','weather_ack_timeouts','weather_data_sent','weather_definitions_sent','weather_hourly_records','weather_daily_records','weather_definition_records','weather_current_records','weather_requests_coalesced','weather_requests_zero_hours','weather_requests_hourly','weather_requests_hours_capped','weather_request_transfers','weather_automatic_transfers','weather_gdi_packets','weather_gdi_parse_errors','weather_gdi_fragment_timeouts','weather_gdi_unsupported','weather_gc_oauth_requests','weather_di_oauth2_requests','weather_oauth2_requests','weather_credential_responses','weather_credential_capability_queries','weather_http_service_packets','weather_http_oauth_requests','weather_http_weather_requests','weather_legacy_auth_messages','weather_capability_messages','weather_activation_sent','weather_activation_before_ready','weather_activation_after_ready','weather_activation_call_deferred','weather_activation_acks','weather_activation_rejected','weather_activation_bad_acks','weather_activation_timeouts','weather_activation_unmatched_acks','weather_activation_extended_replies','weather_activation_request_fallbacks','weather_requests_accepted','weather_request_format_zero','weather_request_format_one','weather_request_format_other','weather_activation_extension_zero','weather_activation_extension_nonzero','weather_http_invalid_requests','weather_http_raw_requests','weather_http_source_unavailable','weather_http_size_refusals','weather_http_busy','weather_http_xfer_offered','weather_http_raw_responses','weather_http_xfer_reads','weather_http_xfer_final_chunks','weather_http_response_errors','weather_http_response_timeouts','weather_http_unmatched_acks','weather_http_response_chunks_sent','weather_http_responses_acked')
    weather_keys+=('weather_activation_zero_extension_accepted', 'weather_gdi_requests', 'weather_gdi_responses', 'weather_credential_type_alpha', 'weather_credential_type_generic', 'weather_credential_type_music', 'weather_credential_type_other', 'weather_credential_sip_messages', 'weather_location_capability_queries', 'weather_http_capability_queries', 'weather_http_encryption_key_present', 'weather_feature_capability_responses', 'weather_http_unknown_weather_path', 'weather_http_other_oauth_path', 'weather_http_other_garmin_endpoint', 'weather_http_other_host', 'weather_http_url_invalid', 'weather_http_auth_path_other_host', 'weather_http_method_get', 'weather_http_method_other', 'weather_http_method_missing', 'weather_http_encrypted_raw_requests', 'weather_http_headers_present', 'weather_http_unhandled_rpc_shape', 'weather_http_capability_responses', 'weather_http_uri_invalid', 'weather_http_endpoint_refused', 'weather_http_method_or_body_refused', 'weather_http_ciq_requests', 'weather_http_ciq_responses', 'weather_http_ciq_format_refused', 'weather_http_ciq_uncompressed_replies', 'weather_http_ciq_acks', 'weather_http_raw_acks', 'weather_http_ciq_success_acks', 'weather_http_raw_success_acks', 'weather_http_raw_gzip_replies', 'weather_http_queued', 'weather_location_requests', 'weather_location_nonstandard_refused', 'weather_location_unavailable', 'weather_location_responses', 'weather_location_responses_acked', 'weather_location_replies_acked', 'weather_location_subscription_requests', 'weather_location_subscription_refused', 'weather_http_rpc_ciq', 'weather_http_rpc_ciq_response', 'weather_http_rpc_image', 'weather_http_rpc_image_response', 'weather_http_rpc_raw', 'weather_http_rpc_raw_response', 'weather_http_rpc_oauth', 'weather_http_rpc_oauth_response', 'weather_http_rpc_oauth_complete', 'weather_http_rpc_oauth_complete_response', 'weather_http_rpc_open_webpage', 'weather_http_rpc_other')
    weather_keys+=('weather_location_push_sent','weather_location_push_acks','weather_location_push_errors','weather_location_push_timeouts','weather_fit_validation_errors')
    # UTC timestamps describe protocol events, never FIT sample times. Only
    # the last 128 known events; reject arbitrary values and strip extras.
    event_names=frozenset(('link-initializing','link-connected','link-lost','link-closed',
        'capabilities-received','sync-ready-sent','sync-ready-ack','sync-ready-rejected','time-request-received','sync-request-received',
        'mode-request-only','mode-automatic','fit-forecast-dates','fit-observation-time','location-push-enabled','location-push-disabled',
        'activation-sent','activation-ack','activation-rejected','activation-unexpected-reply','activation-extended-reply','activation-timeout','activation-disabled',
        'source-valid','source-unavailable','fit-request-received','fit-request-accepted','fit-request-refused','fit-request-transfer','fit-automatic-transfer',
        'fit-definition-sent','fit-definition-ack','fit-data-sent','fit-data-ack','fit-transfer-acknowledged','fit-rejected','fit-timeout','fit-source-changed','fit-disabled',
        'location-push-sent','location-push-ack','location-push-rejected','location-push-timeout',
        'test-started','test-acknowledged','test-failed','test-cancelled','test-location-settled',
        'gdi-request-received','gdi-response-received','gdi-unsupported','gdi-http-observed','gdi-http-auth','gdi-credential-request','gdi-credential-capability',
        'gdi-http-weather-request','gdi-location-query','gdi-response-sent','gdi-response-ack','gdi-response-rejected','gdi-response-timeout','gdi-parse-error'))
    events=row.get('weather_events')
    if isinstance(events,list):
        clean_events=[]
        for item in events[-128:]:
            if not isinstance(item,dict) or not isinstance(item.get('event'),str) or item['event'] not in event_names:continue
            event={k:item.get(k) for k in ('utc_ms','elapsed_ms','session')}
            if not all(type(v) is int and 0<=v<=limit for v,limit in zip(event.values(),(4102444800000,10000000000,1000000000))):continue
            clean_events.append(dict(event, event=item['event']))
        if clean_events:result['weather_events']=clean_events
    if row.get('media_playback_state') in ('playing','paused','stopped'):result['media_playback_state']=row['media_playback_state']
    for phase in ('armed','pause','idle','attempt','dispatched','method_error','observed','first_advance','stable','interrupted','finished','sms','delayed_pause'):
        k='music_resume_'+phase+'_utc_ms'
        if type(row.get(k)) is int and 0<row[k]<=4102444800000:result[k]=row[k]
    resume_results=('cancelled-manual','cancelled-disabled','cancelled-inventory','cancelled-new-call','cancelled-player',
                    'cancelled-playback-changed','cancelled-link','observed','unverified','skipped-no-pause','already-playing','refused',
                    'stable','stable-status-only','interrupted','verification-gap','unverified-position','sms-no-pause','superseded-sms')
    if row.get('music_resume_last_result') in resume_results:result['music_resume_last_result']=row['music_resume_last_result']
    if row.get('music_resume_state') in ('idle','in-call','settling','verifying','checking-stability','waiting-sms-pause'):result['music_resume_state']=row['music_resume_state']
    if row.get('sms_signal_state') in ('disabled','listening','unavailable','registration-failed'):result['sms_signal_state']=row['sms_signal_state']
    if row.get('music_resume_cause') in ('call','sms','post-call-sms'):result['music_resume_cause']=row['music_resume_cause']
    if row.get('music_resume_pre_call_evidence') in ('matched-prior-playing','no-recent-playing','original-unavailable'):result['music_resume_pre_call_evidence']=row['music_resume_pre_call_evidence']
    if row.get('music_resume_source') in ('companion','natural'):result['music_resume_source']=row['music_resume_source']
    if row.get('music_resume_interruption_state') in ('paused','stopped'):result['music_resume_interruption_state']=row['music_resume_interruption_state']
    if row.get('music_resume_delayed_state') in ('idle','pause-retained','sms-correlated','expired','revoked','native-playing'):
        result['music_resume_delayed_state']=row['music_resume_delayed_state']
    resume_keys=tuple('music_resume_'+x.replace('-','_') for x in resume_results)+('music_resume_armed','music_resume_pause_observed',
                 'music_resume_skipped_no_playing','music_resume_attempted','music_resume_dispatched','music_resume_method_errors',
                 'music_resume_delay_ms','music_resume_stability_ms','music_resume_interruption_ms','music_resume_play_samples','music_resume_position_reads',
                 'music_resume_position_advances','call_lifecycle_started','call_lifecycle_ended','sms_signals_received','sms_signal_registration_errors',
                 'music_resume_call_armed','music_resume_sms_armed','music_resume_post_call_sms_armed',
                 'music_resume_call_attempted','music_resume_sms_attempted','music_resume_post_call_sms_attempted',
                 'music_resume_delayed_pause_retained','music_resume_delayed_sms_correlated','music_resume_delayed_expired',
                 'music_resume_delayed_revoked','music_resume_delayed_native_playing','music_resume_delayed_sms_ms')
    for key in resume_keys:
        v=row.get(key)
        if type(v) is int and 0<=v<=1000000000:result[key]=v
    resume_event_names=frozenset(resume_results+('armed','pause-observed','skipped-no-playing','call-idle','play-attempt',
        'play-dispatched','play-method-error','natural-playing','playing-observed','position-advancing',
        'watch-play-pause','watch-play','watch-pause','watch-next','watch-previous','watch-transport',
        'sms-received','sms-armed','sms-during-call','sms-deferred-or-coalesced','sms-no-eligible-playing','pre-call-matched','delayed-pause-retained','delayed-sms-correlated',
        'delayed-expired','delayed-revoked','delayed-native-playing'))
    events=row.get('music_resume_events')
    if isinstance(events,list):
        clean=[]
        for item in events[-64:]:
            if not isinstance(item,dict) or not isinstance(item.get('event'),str) or item['event'] not in resume_event_names:continue
            event={k:item.get(k) for k in ('utc_ms','elapsed_ms')}
            if not all(type(v) is int and 0<=v<=limit for v,limit in zip(event.values(),(4102444800000,10000000000))):continue
            if type(item.get('session')) is int and 0<=item['session']<=1000000000:event['session']=item['session']
            clean.append(dict(event,event=item['event']))
        if clean:result['music_resume_events']=clean
    for name,names,limit in (
            ('media_playback_events',('playing','paused','stopped','unavailable','unknown'),64),
            ('sms_arrival_events',('sms-received',),32),
            ('call_lifecycle_events',('call-busy','call-idle','call-inventory-changed','call-inventory-unknown'),32)):
        events=row.get(name)
        if isinstance(events,list):
            clean=[]
            for item in events[-limit:]:
                if not isinstance(item,dict) or item.get('event') not in names:continue
                event={k:item.get(k) for k in ('utc_ms','elapsed_ms')}
                if not all(type(v) is int and 0<=v<=bound for v,bound in zip(event.values(),(4102444800000,10000000000))):continue
                if type(item.get('session')) is int and 0<=item['session']<=1000000000:event['session']=item['session']
                clean.append(dict(event,event=item['event']))
            if clean:result[name]=clean
    command_keys=tuple(label+'_'+suffix for label in ('play_pause','next','previous','volume_up','volume_down','play','pause') for suffix in ('received','dispatched','failed','rate_limited'))
    track_keys=tuple(label+'_'+suffix for label in ('next','previous') for suffix in ('changed','restarted','unchanged','unverified','superseded'))
    for k in ('connections','connection_attempts','disconnects','consecutive_failures','retry_seconds','connect_ms','first_metadata_ms','capability_queries','commands_received','commands_applied','commands_failed','unsupported_commands','rate_limited','metadata_updates','media_errors','media_signals','media_owner_changes','media_player_changes','media_seek_signals','duration_direct_reads','duration_available_samples','duration_missing_samples','position_direct_reads','position_direct_unavailable','position_getall_fallback','position_missing_samples','position_positive_samples','position_zero_samples','position_advances','track_metadata_updates','playback_updates','duration_sent','position_sent','music_update_ack_ok','music_update_ack_error','position_out_of_range','position_nanosecond_samples','position_nanosecond_confirmations','position_microsecond_confirmations','rate_default_samples','metadata_text_padded_fields','metadata_text_padded_updates')+command_keys+track_keys+weather_keys+('call_backend_errors','call_permission_errors','call_rings_seen','call_action_dispatched','call_action_failed','call_accept_dispatched','call_reject_dispatched','call_notifications_sent','call_notifications_removed','call_data_ack_ok','call_data_ack_error','call_update_ack_ok','call_update_ack_error','call_subscription_requests','call_stale_commands','call_actions_received','call_actions_queued','call_actions_refused','call_attribute_errors','call_attribute_responses','call_signal_setup_errors','call_state_signals','call_incoming_signals','call_signal_detected','call_poll_detected','call_action_attempted','call_action_not_attempted','call_method_errors','call_method_timeouts','call_action_unverified','call_accept_observed','call_reject_observed','call_accept_observed_after_error','call_reject_observed_after_error','call_update_ack_ambiguous','call_data_ack_ambiguous'):
        if type(row.get(k)) is int and 0<=row[k]<=1000000000:result[k]=row[k]
    # Relative aggregates only. Explicit stage names and bounded numbers;
    # reject embedded identifiers, raw samples, timestamps or arbitrary fields.
    stages=('signal_to_detect','detect_inventory','detect_to_update','update_write','update_to_ack','update_to_attributes','attributes_to_data','data_to_ack','detect_to_attributes_ack','action_queue','action_method','action_to_observed')
    latency=row.get('call_latency',{})
    clean={}
    if isinstance(latency,dict):
        for stage in stages:
            item=latency.get(stage)
            if not isinstance(item,dict):continue
            summary={k:item.get(k) for k in ('samples','total_ms','max_ms','last_ms')}
            if not all(type(v) is int and 0<=v<=1000000000 for v in summary.values()):continue
            if not 0<summary['samples'] or not summary['last_ms']<=summary['max_ms']<=min(120000,summary['total_ms']):continue
            clean[stage]=summary
    if clean:result['call_latency']=clean
    return result

def companion_config_report(db):
    flags=('music','calls','weather','findphone','notifications','sms_fallback','music_resume','music_resume_sms','weather_request_only','weather_fit_forecast_dates','weather_proactive_location')
    def clean(cfg):
        return {k:cfg[k] for k in flags if isinstance(cfg,dict) and type(cfg.get(k)) is bool}
    cfg=get(db,'ble_companion',{})
    active=bool(isinstance(cfg,dict) and cfg.get('device'))
    result=dict(active=active,features=clean(cfg))
    saved=get(db,'ble_companion_saved',{})
    if active and isinstance(saved,dict):result['saved_for_active_watch']=clean(saved.get(cfg['device']))
    raw=get(db,'ble_companion_config_events',[])
    allowed=('companion-restored','companion-stopped','music-enable','music-disable','calls-enable','calls-disable','weather-enable',
             'weather-disable','findphone-enable','findphone-disable','notifications-enable','notifications-disable','sms-fallback-enabled','sms-fallback-disabled','resume-enabled','resume-disabled','sms-resume-enabled','sms-resume-disabled','weather-test-requested','weather-request-only','weather-fit-forecast-dates','weather-proactive-location',
             'music-resume-enabled','music-resume-disabled')
    events=[]
    if isinstance(raw,list):
        for event in raw[-32:]:
            if isinstance(event,dict) and event.get('action') in allowed and type(event.get('utc_ms')) is int and 0<event['utc_ms']<=4102444800000 and type(event.get('active')) is bool:
                events.append(dict(action=event['action'],utc_ms=event['utc_ms'],active=event['active'],**clean(event)))
    result['events']=events
    return result

def snapshot(db):
    return dict(schema=19,app_version='0.52.11',exported_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                privacy='Structural metadata and bounded protocol event times only; excludes filenames, identifiers, paths, coordinates, credentials, FIT sample times and values, notification titles, text, app IDs and tokens.',
                usb=report_sync(get(db,'last',{})),bluetooth=report_sync(get(db,'ble_last',{})),
                usb_live=fields(get(db,'live',{}),STATUS_KEYS+('phase','error_class','errno','exit_code')),
                usb_attempt=fields(usb_jobs.status(db),('mode','code','error','requested','started','finished','finished_import','transport','helper_build','phase','backend','count','total','added','error_class','errno','exit_code')),
                bluetooth_live=fields(get(db,'ble_live',{}),STATUS_KEYS+('link_connected','services_resolved')),
                bluetooth_companion=companion_report(get(db,'ble_live',{}).get('companion',{})),
                bluetooth_companion_last=companion_report(get(db,'ble_companion_last',{})),
                bluetooth_weather_test=weather_test_report(get(db,'ble_weather_test_last',{})),
                bluetooth_companion_configuration=companion_config_report(db),
                bluetooth_activity_link=activity_link_report(get(db,'ble_activity_link_last',{})),
                bluetooth_explore=explore_report(get(db,'ble_explore_last',{})),
                bluetooth_explore_live=explore_report(get(db,'ble_live',{}).get('explore_progress') or {}),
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
