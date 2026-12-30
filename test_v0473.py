# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic regression tests for stale suffixes on watch metadata updates."""
import json,unittest
from collections import Counter
from test_v0471 import entities
from test_v046 import Media
from test_ble import Peer
from companion import CompanionSession,entity_update,MUSIC_UPDATE,text_field
import diagnostics

TITLE=(2,2)
ARTIST=(2,0)
ALBUM=(2,1)
PLAYER=(0,0)
PLAYBACK=(0,1)
DURATION=(2,3)
VOLUME=(0,2)

class V0473(unittest.TestCase):
    def test_shorter_title_overwrites_old_suffix(self):
        previous={TITLE:'An exceptionally long title'}
        current={TITLE:'Short'}
        counts=Counter()
        encoded=entities(entity_update(current,previous,counts))[TITLE]
        # Simulate the reported receiver behavior: only overwrite the prefix.
        screen=previous[TITLE]
        screen=encoded+screen[len(encoded):]
        self.assertEqual(screen.rstrip(),'Short')
        self.assertEqual(counts['metadata_text_padded_fields'],1)
        self.assertEqual(current[TITLE],'Short')
    def test_clear_disappearing_metadata(self):
        old={TITLE:'Old title',ARTIST:'Old artist',ALBUM:'Old album',PLAYER:'Old player'}
        result=entities(entity_update(dict.fromkeys(old,''),old))
        self.assertEqual(result,{k:' '*len(v) for k,v in old.items()})
    def test_equal_or_longer_title_is_not_padded(self):
        for value in ('New','Longer title','Old'):
            self.assertEqual(entities(entity_update({TITLE:value},{TITLE:'Old'}))[TITLE],value)
    def test_utf8_character_and_byte_prefix_overwrite(self):
        for before,after in [('Über den Wolken','山'),('ABCD','ééé'),('ÄÄÄÄ','A'),('🌲' * 12,'Hi')]:
            value=entities(entity_update({TITLE:after},{TITLE:before}))[TITLE]
            self.assertEqual((value+before[len(value):]).rstrip(),after)
            wire=value.encode(); old=before.encode()
            self.assertEqual((wire+old[len(wire):]).decode().rstrip(),after)
    def test_sanitized_metadata_and_length_limit(self):
        previous={TITLE:'a'*252+'\n'}
        value='🌲'*300+'\n'
        frame=entity_update({TITLE:value},previous)
        self.assertEqual(frame[0],len(frame)-1)
        self.assertLessEqual(len(frame)-4,252)
        self.assertEqual(entities(frame)[TITLE],text_field(value).decode())
    def test_numeric_fields_unchanged(self):
        old={PLAYBACK:'1,1.0,123.000',DURATION:'1234',VOLUME:'0.99'}
        new={PLAYBACK:'0,0.0,0.000',DURATION:'30',VOLUME:'0.5'}
        self.assertEqual(entities(entity_update(new,old)),new)
    def test_session_order_timing_and_no_repeat_padding(self):
        m=Media();p=Peer();s=CompanionSession(p,123,m);s.music_peer=True
        m.fields.update({TITLE:'Long synthetic track',ARTIST:'Long artist',DURATION:'300',PLAYBACK:'1,1.0,100.000'})
        s.refresh_media()
        m.fields.update({TITLE:'Hi',ARTIST:'A',DURATION:'180',PLAYBACK:'1,1.0,0.100'})
        s.last_media_poll=0;s.refresh_media()
        packets=[entities(body) for k,body,_ in p.sent if k==MUSIC_UPDATE]
        self.assertEqual(len(packets),4)
        self.assertEqual(packets[-2][TITLE],'Hi'+' '*(len('Long synthetic track')-2))
        self.assertEqual(packets[-2][ARTIST].rstrip(),'A')
        self.assertEqual(packets[-2][DURATION],'180')
        self.assertEqual(packets[-1],{PLAYBACK:'1,1.0,0.100'})
        self.assertEqual(s.last_static[TITLE],'Hi')
        self.assertEqual(s.counts['metadata_text_padded_fields'],2)
        self.assertEqual(s.counts['metadata_text_padded_updates'],1)
        m.fields[PLAYBACK]='1,1.0,5.000';s.last_media_poll=0;s.last_update=0;s.refresh_media()
        self.assertEqual(entities(p.sent[-1][1]),{PLAYBACK:'1,1.0,5.000'})
        self.assertEqual(s.counts['track_metadata_updates'],2)
        self.assertEqual(s.counts['metadata_text_padded_updates'],1)
    def test_no_player_clears_previous_text(self):
        m=Media();p=Peer();s=CompanionSession(p,123,m);s.music_peer=True;s.refresh_media()
        m.snapshot=lambda:None
        s.last_media_poll=0;s.refresh_media()
        self.assertEqual(entities(p.sent[-2][1])[TITLE],' '*len('Synthetic tune'))
        self.assertEqual(entities(p.sent[-1][1]),{PLAYBACK:'0,0.0,0.000'})
    def test_privacy_safe_counters(self):
        data=diagnostics.companion_report(dict(state='connected',metadata_text_padded_fields=3,metadata_text_padded_updates=2,title='Private title'))
        self.assertEqual(data,dict(state='connected',metadata_text_padded_fields=3,metadata_text_padded_updates=2))
        self.assertNotIn('Private title',json.dumps(data))

if __name__=='__main__':unittest.main()
