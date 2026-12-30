# Historical activities — 0.38.0 physical test plan

## Observed on Instinct 2S Solar (firmware 17.22)

- 0.37.0 active Bluetooth pending: 1296 B, 80 FIT entries, 46 selected; default/all: 1328 B, 82 FIT entries, 47 selected. Each listed three type-4 references, but all were recognized as Health Snapshots, not ordinary activities.
- Final Bluetooth import: 2 new health files, 43 known references (including three snapshots), 2 rejected. Standard/original directory: 32 B, zero entries. Separate GDI capability response did not advertise FileAccess.
- USB Verify: 5 new, 238 known, 2 skipped; three new snapshots, two new health files, no new ordinary activities. This count did not separate previously known activities before 0.38.0.
- Rejected USB filenames: `GCT00509.fit` and `GCSN5639.fit`. File types/message contents are not yet established. Bluetooth had two rejected metrics-category references, but it is not established that they are the same files.
- User confirmed recorded activities are shown in watch History. Manual Pulse Ox was visible after USB sync. No evidence of a timezone problem.

## Test sequence

1. Back up the local app inbox and database. Close the app and unzip the complete 0.38.0 bundle on the phone.
2. Run `bash install-phone.sh` as the normal user. This updates both the app and the independently running USB/Bluetooth helpers.
3. Attach the watch using the known working USB setup. In **Devices → Watches → USB**, choose **Verify all files**. This performs the bounded recovery search. It is read-only on the watch.
4. Inspect **Imported content**, **Full USB recovery scan**, and the two named **Unsupported FIT** cards. Note whether any new **or known** ordinary activities were found. If there are many rejected files, use the cards with the exact two filenames.
5. Check **Activities → Filter → All**. Allow the local inbox re-index to complete. A genuine FIT Activity Summary is identified as a summary; no missing GPS route is fabricated.
6. Disconnect USB and use **Devices → Watches → Bluetooth → Verify all Bluetooth files**. Wait for the final import state. It tries both legacy sessions and all documented directory views, and performs a bounded inspection of formerly skipped categories 58, 72 and 74 in unfiltered listings. No remote flags are changed.
7. Review **Watch directory attempts**, **Imported content**, **Watch file catalog**, **Additional FIT investigation**, **Activity candidate details**, and the rejection cards. Known reference totals are not necessarily unique files; hash deduplication prevents repeated local copies.

## How to interpret rejection details

- **Valid FIT structure**, with numeric FIT type and message identifiers: the transfer and basic structure were readable, but the importer did not recognize supported content. The identifiers can be compared with the FIT SDK profile. They do not reveal the measurement values or track.
- **Damaged / incomplete**, CRC, decode, or transfer error: a complete validated file was not obtained. It must not be shown as an activity.
- **Catalog type vs FIT type**: one describes a Bluetooth directory entry, the other is declared inside its FIT payload. The payload determines classification. Extra type numbers are not presumed to be workouts.
- If neither a normal recording nor a valid recorded summary exists in the enumerated FITs, the watch could retain a history-database summary after purging the corresponding FIT. Garmin's support forum describes this possibility for other Garmin models; it is not proven for this individual unit. An importer cannot reconstruct unavailable original data. If a past recording was previously synchronized with Garmin Connect, the user can optionally export its original FIT for local import. Do not delete, reset, archive, or unpair the watch merely to test recovery.

Sources: [Garmin official manual upload instructions](https://support.garmin.com/en-CA/?faq=Ht3ZP52Kju075uKvqTqu99); [Garmin community support response about history counts](https://forums.garmin.com/apps-software/mobile-apps-web/f/garmin-connect-web/445496/differences-between-number-of-activities-in-history-and-csv-file-and-fit-file-in-garmin-connect-web/2069002); [Garmin FIT activity file specification](https://developer.garmin.com/fit/file-types/activity); [Gadgetbridge legacy protocol](https://gadgetbridge.org/internals/specifics/garmin-protocol/).

0.38.0 is a **hardware-test preview**. Automated tests use synthetic FITs and simulated peers, not physical Instinct 2S Solar hardware. The successful 0.37.0 health path is preserved. No personal FITs or logs are included in this package.
