# Tracks of the listening page

Made by `science/arrow_20261214/listen/build_tracks.py` from the existing encoders; sources are relative to `science/arrow_20261214/`. Blind order: numpy default_rng(20261219), right answer is B for ['q1', 'q3', 'q4']; q5 is fixed.
Lengths: mapping lengths x the raga's median note; 0.25 s per note for M2, M6, M9a, V4; duets 0.6 s per column; continuous ornament 1 s on ornamented notes (its export's advice), 0.25 s on the others. Cut at the last whole phrase within 75 s.
Check = read back from the notes in tracks.json and equal to the source. The drum keeps strength and low hand only: coil and buried read back exactly, helix/strand from the stroke pattern as counted. Full stroke names decode exactly before export.
Two-part shades are two half-length notes on one pitch. M9b's "release" accent has no code here and is left out. `depth_cents` is peak to peak, as in the timeform export.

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
| q1_a | 28.8 | sonibench/prep.pkl members | A1C4A5/1086-1133 + O60504/460-507 | M9a duet | 47/48 + 48/48 | sequence, both voices |
| q1_b | 28.8 | sonibench/prep.pkl members | A5DR93/227-274 + Q6BVC2/250-297 | M9a duet | 46/48 + 46/48 | sequence, both voices |
| q2_a | 73.2 | voices/vc.py | PF12796_8832 | V1 | 61/88 | sequence, coil and buried; helix/strand 61/61 |
| q2_b | 74.6 | voices/vc.py | PF02770_6823 | V1 | 72/91 | sequence, coil and buried; helix/strand 72/72 |
| q3_a | 28.2 | sonibench/sb.py | PF00042_346 | M2 | 113/113 | sequence |
| q3_b | 67.2 | sonibench2/export/Globin_Yaman.json | PF00042_346 | M9a | 113/113 | sequence |
| q4_a | 45.5 | voices/vc.py, shuffled | PF00018_137 | V1+V4 | 47/47 | sequence, coil and buried; helix/strand 47/47 |
| q4_b | 38.5 | voices/vc.py | PF00018_137 | V1+V4 | 47/47 | sequence, coil and buried; helix/strand 47/47 |
| q5_a | 19.8 | voices/vc.py | PF00018_137 | V4 | 47/47 | sequence |
| q5_b | 19.5 | voices/vc.py, one substitution | PF00018_137 | V4 | 47/47 | sequence |
