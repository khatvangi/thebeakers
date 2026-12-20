# Tracks of the listening page

Made by `science/arrow_20261214/listen/build_tracks.py` from the existing encoders; sources are relative to `science/arrow_20261214/`. Blind order: numpy default_rng(20261219), right answer is B for ['q1', 'q3', 'q4']; q5 is fixed.
Lengths: mapping lengths x the raga's median note; 0.25 s per note for M2, M6, M9a, V4; duets 0.6 s per column; continuous ornament 1 s on ornamented notes (its export's advice), 0.25 s on the others. Cut at the last whole phrase within 75 s.
Check = read back from the notes in tracks.json and equal to the source. The drum keeps strength and low hand only: coil and buried read back exactly, helix/strand from the stroke pattern as counted. Full stroke names decode exactly before export.
Two-part shades are two half-length notes on one pitch. M9b's "release" accent has no code here and is left out. `depth_cents` is peak to peak, as in the timeform export.

**Schema.** `tonic_hz`; `tracks`: `id, title, what, raga, seconds, drone_semitones, voices [{name, notes}], drum`; a note is `[start s, length s, semitones from middle Sa, ornament 0 steady / 1 glide / 2 oscillation, accent 0-2]`, with `depth_cents, rate_hz` added in continuous_ornament; a stroke is `[start s, strength 0-2, low hand 0/1]`. `groups`: `title, what, tracks`. `tests`: `id, question, a, b, answer, why` and optionally `options` (default A, B, Cannot tell).

**Real singing.** Fixed rule: the first recording by sorted id with at least 300 notes in the raga; from the first phrase that starts at 30 s or later to the last phrase end within 60-75 s, or, if no phrase ends there, the last note within 75 s. Source: Indian art music raga recognition dataset, Zenodo 7278506 (features only; no audio is redistributed). Ornament "other" (no clear class) is played steady.
- real_yaman: H053 (MusicBrainz 37c79233-b5d7-4517-a393-37784702c4ce), from 36.24 s, 32 notes, ends at a phrase end; notes of class "other": 0.
- real_mohanam: C017 (MusicBrainz 0a1c2ae7-e933-458d-afac-fa081338d5de), from 30.92 s, 67 notes, ends inside a long phrase; notes of class "other": 5.
- real_kalyani: C042 (MusicBrainz 19b4b0aa-a8fd-43d1-be38-4119abf7f8ca), from 37.32 s, 40 notes, ends at a phrase end; notes of class "other": 1.

**Slides.** The note table keeps only stretches of 100 ms or more within 35 cents of a semitone, so slides and very short notes are missing. The pitch track tells what is in a gap (its melody may be the voice or an accompanying instrument). An unvoiced stretch of 0.25 s or more is a pause and stays silent. Voiced time before the first pause is added to the earlier note, voiced time after the last pause to the next note, which then starts earlier. A gap without a pause is closed: the earlier note is held to the start of the next one, and if it was steady and the gap is longer than 0.15 s its ornament becomes glide. Pitches do not change; every note covers at least its source note.
`slide_next: true` on a track: a glide that touches the next note (within 0.03 s) is played steady and then slides to the next pitch over its last 40%, at most 0.4 s. That timing is ours. A glide before a pause is still a rise into its own note from 80 cents below. globin_v1v4_realtime has no such field, because its ornaments carry the residue.
- Yaman: 21 of 31 gaps closed, 9 steady notes made glides, 27 notes end later, 9 start earlier; voiced but silent 10.2 s in the table, 0.2 s here; pauses filled 0.0 s; all silence 28.0 s in the table, 18.0 s here.
- Mohanam: 51 of 66 gaps closed, 22 steady notes made glides, 63 notes end later, 14 start earlier; voiced but silent 40.8 s in the table, 3.5 s here; pauses filled 0.0 s; all silence 52.8 s in the table, 15.5 s here.
- Kalyani: 30 of 39 gaps closed, 16 steady notes made glides, 38 notes end later, 7 start earlier; voiced but silent 34.3 s in the table, 1.4 s here; pauses filled 0.0 s; all silence 50.8 s in the table, 17.9 s here.
What is still voiced but silent lies between two pauses and touches neither note; sounding it would mean filling a pause or adding a note.

**Controls.** ctrl_random_yaman draws from the note census of the 11 Yaman recordings (octaves kept), rng([20261219, 1]); ctrl_chain_yaman from the S4 chain of sonibench/s45.py, rng([20261219, 2]), first note from the census, the chain running on across silences. Neither repeats a note directly, because the chain was fitted with repeats merged. The census and the chain include H053 itself. Both, and q6 and q7, use the times, the ornaments and the slides of real_yaman, so only pitches differ; globin_v1v4_realtime keeps the globin's own ornaments.

**Equal lengths.** q3: both end at 28.00 s, the phrase end of M9a nearest to the end of M2. q4: the shuffled piece ends at 38.49 s, its phrase end nearest to the end of the real one (38.55 s).

| track | s | source | domain | mapping | residues | check passed |
|---|---|---|---|---|---|---|
| globin_m2 | 28.2 | sonibench/sb.py | PF00042_346 | M2 | 113/113 | sequence |
| globin_m6 | 74.8 | sonibench/sb.py | PF00042_346 | M6 | 101/113 | sequence |
| globin_m9a | 67.2 | sonibench2/export/Globin_Yaman.json | PF00042_346 | M9a | 113/113 | sequence |
| globin_m9b | 73.6 | sonibench2/export/Globin_Yaman.json | PF00042_346 | M9b | 76/113 | sequence |
| globin_v1 | 73.2 | voices/vc.py | PF00042_346 | V1 | 79/113 | sequence, coil and buried; helix/strand 79/79 |
| globin_v1v4 | 74.7 | voices/vc.py | PF00042_346 | V1+V4 | 68/113 | sequence, coil and buried; helix/strand 68/68 |
| sh3_v1v4 | 38.5 | voices/vc.py | PF00018_137 | V1+V4 | 47/47 | sequence, coil and buried; helix/strand 47/47 |
| tetr_v1v4 | 31.3 | voices/vc.py | PF00440_2688 | V1+V4 | 45/45 | sequence, coil and buried; helix/strand 45/45 |
| sh3_theme | 17.0 | voices/export/SH3_1_Mohanam_theme.json | consensus | M9a | 48/48 | sequence |
| sh3_member | 23.8 | sonibench2/export/SH3_1_Mohanam.json | PF00018_137 | M9a | 47/47 | sequence |
| duet_globin | 70.2 | voices/export/Globin_Yaman_duet.json | P01983/27-137 + P83270/27-138 | M9a duet | 109/111 + 109/112 | sequence, both voices |
| duet_sh3 | 28.8 | voices/export/SH3_1_Mohanam_duet.json | P87378/131-177 + Q9QY53/161-207 | M9a duet | 47/47 + 46/47 | sequence, both voices |
| duet_tetr | 28.2 | voices/export/TetR_N_Kalyani_duet.json | P0ACU2/23-69 + Q88FX7/20-66 | M9a duet | 47/47 + 46/47 | sequence, both voices |
| lineage_root | 18.8 | timeform/export/lineage_SH3_1_Mohanam.json | Node96 | M9a | 47/47 | sequence |
| lineage_mid | 18.5 | timeform/export/lineage_SH3_1_Mohanam.json | Node16 | M9a | 47/47 | sequence |
| lineage_leaf | 23.5 | timeform/export/lineage_SH3_1_Mohanam.json | P06239/67-113 | M9a | 46/46 | sequence |
| lineage_all | 62.8 | the three above | the three above | M9a | all | same notes as the three |
| globin_m10 | 74.5 | voices/export/Globin_Yaman_M10.json | PF00042_346 | M10 | 112/113 | sequence, coil and buried; helix/strand 112/112 |
| free_rhythm | 73.4 | timeform/export/fullchain_2gzvA_Malkauns.json | 2gzvA | M9a, free rhythm | 17/114 | sequence, free-rhythm flag |
| continuous_ornament | 74.2 | timeform/export/ornaments_PF00042_346_Yaman.json | PF00042_346 | M9a, continuous ornament | 57/113 | sequence, exposure level, contact class |
| real_yaman | 60.9 | mlayers/tables/note_layers.parquet | H053 from 36.2 s | sung notes | none | 32 notes, in order, no overlap |
| real_mohanam | 74.4 | mlayers/tables/note_layers.parquet | C017 from 30.9 s | sung notes | none | 67 notes, in order, no overlap |
| real_kalyani | 71.9 | mlayers/tables/note_layers.parquet | C042 from 37.3 s | sung notes | none | 40 notes, in order, no overlap |
| globin_v1v4_realtime | 60.9 | globin_v1v4 + real_yaman | PF00042_346 | V1+V4, real_yaman rhythm | 18/113 | pitches and ornaments of globin_v1v4 |
| ctrl_chain_yaman | 60.9 | sonibench/s45.py | none | first-order chain | none | times of real_yaman |
| ctrl_random_yaman | 60.9 | sonibench/s45.py | none | random notes | none | times of real_yaman |
| q1_a | 28.8 | sonibench/prep.pkl members | A1C4A5/1086-1133 + O60504/460-507 | M9a duet | 47/48 + 48/48 | sequence, both voices |
| q1_b | 28.8 | sonibench/prep.pkl members | A5DR93/227-274 + Q6BVC2/250-297 | M9a duet | 46/48 + 46/48 | sequence, both voices |
| q2_a | 73.2 | voices/vc.py | PF12796_8832 | V1 | 61/88 | sequence, coil and buried; helix/strand 61/61 |
| q2_b | 74.6 | voices/vc.py | PF02770_6823 | V1 | 72/91 | sequence, coil and buried; helix/strand 72/72 |
| q3_a | 28.0 | sonibench/sb.py | PF00042_346 | M2 | 112/113 | sequence |
| q3_b | 28.0 | sonibench2/export/Globin_Yaman.json | PF00042_346 | M9a | 54/113 | sequence |
| q4_a | 38.5 | voices/vc.py, shuffled | PF00018_137 | V1+V4 | 40/47 | sequence, coil and buried; helix/strand 40/40 |
| q4_b | 38.5 | voices/vc.py | PF00018_137 | V1+V4 | 47/47 | sequence, coil and buried; helix/strand 47/47 |
| q5_a | 19.8 | voices/vc.py | PF00018_137 | V4 | 47/47 | sequence |
| q5_b | 19.5 | voices/vc.py, one substitution | PF00018_137 | V4 | 47/47 | sequence |
| q6_a | 60.9 | real_yaman | H053 | real_yaman rhythm and ornaments | none | times of real_yaman |
| q6_b | 60.9 | globin_v1v4 pitches | PF00042_346 | real_yaman rhythm and ornaments | none | times of real_yaman |
| q7_a | 60.9 | globin_v1v4 pitches | PF00042_346 | real_yaman rhythm and ornaments | none | times of real_yaman |
| q7_b | 60.9 | ctrl_random_yaman | none | real_yaman rhythm and ornaments | none | times of real_yaman |
