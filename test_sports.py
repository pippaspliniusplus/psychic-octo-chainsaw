# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic FIT data and old SQLite cache regression tests, no watch required."""
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
sys.path.insert(0, "app")
import fit
import mobile
import sports
from oecommon import database

def message(global_num, fields, local=0):
    """Single definition and data message; fields contain number, base type, bytes."""
    return (bytes([0x40 | local, 0, 0]) + struct.pack("<H", global_num)
            + bytes([len(fields)])
            + b"".join(bytes([number, len(raw), base]) for number,base,raw in fields)
            + bytes([local]) + b"".join(raw for _,_,raw in fields))

def record(sport, sub=None, name=None):
    fields = [(2, 0x86, struct.pack("<I", 1100000000)), (5, 0, bytes([sport]))]
    if sub is not None:
        fields.append((6, 0, bytes([sub])))
    if name is not None:
        fields.append((110, 7, name.encode() + b"\0"))
    return message(18, fields)

def sport_message(sport, sub, name):
    return message(12, [(0, 0, bytes([sport])), (1, 0, bytes([sub])),
                        (3, 7, name.encode() + b"\0")])

def make_fit(*messages):
    payload = message(0, [(0, 0, b"\x04")]) + b"".join(messages)
    data = struct.pack("<BBHI4s", 12, 16, 100, len(payload), b".FIT") + payload
    return data + struct.pack("<H", fit.crc16(data))

class SportTests(unittest.TestCase):
    def get_summary(self, *messages):
        s = fit.summary(make_fit(*messages))
        self.assertEqual(s.state, fit.FileState.WHOLE)
        return s

    def test_health_snapshot_code_60(self):
        s = self.get_summary(record(60))
        self.assertEqual((s.sport, s.sub_sport, s.sport_name), (60, None, None))
        self.assertEqual(sports.labels(s.sport, s.sub_sport, s.sport_name),
                         ("Health Snapshot", "Health Snapshot"))

    def test_profile_name_overrides_unknown_enum(self):
        s = self.get_summary(record(200, 0, "My custom workout"))
        self.assertEqual(s.sport_name, "My custom workout")
        self.assertEqual(sports.labels(s.sport, s.sub_sport, s.sport_name),
                         ("My custom workout", "My custom workout"))

    def test_sport_message_names(self):
        s = self.get_summary(sport_message(60, 0, "Example"),
                             record(60, 0), sport_message(2, 0, "Bike"))
        self.assertEqual(s.sport_name, "Example")
        s = self.get_summary(record(60, 0), sport_message(60, 0, "Name after session"))
        self.assertEqual(s.sport_name, "Name after session")

    def test_wrong_subtype_name_not_used(self):
        s = self.get_summary(record(2, 46), sport_message(2, 7, "Road"))
        self.assertIsNone(s.sport_name)
        self.assertEqual(sports.labels(s.sport, s.sub_sport), ("Gravel cycling", "Gravelbike"))

    def test_unknown_sport_known_subtype(self):
        s = self.get_summary(record(200, 62))
        self.assertEqual(sports.labels(s.sport,s.sub_sport), ("Breathwork", "Atemtraining"))

    def test_multisport_not_random_session_name(self):
        s = self.get_summary(record(1, 0, "Running"), record(2, 0, "Cycling"))
        self.assertEqual((s.sport, s.sub_sport, s.sport_name), (18, None, None))
        self.assertEqual(sports.labels(s.sport), ("Multisport", "Multisport"))

    def test_conflicting_names(self):
        s = self.get_summary(record(2, 7, "Name one"), record(2, 7, "Name two"))
        self.assertEqual((s.sport, s.sub_sport, s.sport_name), (2, 7, None))

    def test_profile_string_sanitized(self):
        s = self.get_summary(record(60, 0, "  New\n Name\t  "))
        self.assertEqual(s.sport_name, "New Name")

    def test_published_codes(self):
        self.assertEqual(sports.labels(16), ("Mountaineering", "Bergsteigen"))
        self.assertEqual(sports.labels(21), ("E-biking", "E-Bike"))
        self.assertEqual(sports.labels(62), ("HIIT", "HIIT"))
        self.assertEqual(sports.labels(10,20), ("Strength training", "Krafttraining"))
        self.assertEqual(sports.labels(11,30), ("Casual walking", "Spaziergang"))
        self.assertEqual(sports.labels(88), ("Canoeing", "Kanufahren"))
        self.assertEqual(sports.labels(2,254), ("Cycling", "Radfahren"))
        self.assertEqual(sports.labels(None), ("Activity", "Aktivität"))

    def test_existing_cache_reclassified_without_changing_fit(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_inbox = mobile.INBOX
            try:
                mobile.INBOX = Path(tmp)/"inbox"
                mobile.INBOX.mkdir()
                p = mobile.INBOX/"old.fit"
                data = make_fit(record(200,0,"Custom test sport"))
                p.write_bytes(data)
                st = p.stat()
                old_signature = f"{st.st_ino}:{st.st_size}:{st.st_mtime_ns}:{st.st_ctime_ns}"
                with database(mobile.INBOX.parent) as db:
                    db.execute("INSERT INTO cache VALUES(?,?,?)",
                               (str(p), old_signature, json.dumps({"sport":200})))
                row = mobile.scan()["rows"][0]
                self.assertEqual(row["name_en"], "Custom test sport")
                self.assertEqual(row["name_de"], "Custom test sport")
                self.assertEqual(row["sport"],200)
                self.assertEqual(row["sub_sport"],0)
                self.assertEqual(p.read_bytes(),data)
                self.assertEqual(mobile.scan()["rows"][0],row)
            finally:
                mobile.INBOX = old_inbox

if __name__ == "__main__":
    unittest.main()
