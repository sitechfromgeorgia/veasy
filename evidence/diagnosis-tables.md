# Jobs created since 2026-12-15T06:00:00Z: 139

state | n
--- | ---
queued | 110
failed | 27
done | 1
held | 1

## failed + held, one line each

job | ref | state | attempts | step | cause | last update
--- | --- | --- | --- | --- | --- | ---
ba16df96aac4 | 47806 | held/qa | 1 | render > qa | layout probe after render (text past its box) + length below the window | 2026-12-15T08:16
cc7ba1df0996 | 47837 | failed/content | 1 | write > checks | motion still: a scene stands still > 5 s (too few scenes for the narration) | 2026-12-15T10:14
1ca4cfa71269 | 47842 | failed/content | 1 | write > checks | motion still: a scene stands still > 5 s (too few scenes for the narration) | 2026-12-15T10:19
09a941961311 | 47866 | failed/content | 1 | write > checks | on-screen text longer than the slot (items/titles/labels) | 2026-12-16T04:17
9b33f9a263b8 | 47940 | failed/content | 1 | write > checks | motion still: a scene stands still > 5 s (too few scenes for the narration) | 2026-12-15T12:15
a4641cedb475 | 47900 | failed/content | 1 | write > parse | malformed story JSON read as its say-map: no scenes | 2026-12-15T12:21
2f21e9e046a0 | 47944 | failed/transient | 3 | write > proofread | agy answered nothing: $HOME unset under systemd (proofread held) | 2026-12-16T00:11
a34b3aaec9c2 | 47958 | failed/content | 1 | write > checks | motion still: a scene stands still > 5 s (too few scenes for the narration) | 2026-12-16T06:13
a05c1d81d38f | 47926 | failed/content | 3 | write > checks | Georgian/number rules: K12 K14 K16 K17 K20 KE N2 (quotes, Latin letters, numbers not in the sources) | 2026-12-15T18:14
76fe8a33e32b | 47900 | failed/content | 1 | write > parse | malformed story JSON read as its say-map: no scenes | 2026-12-16T00:13
c7bec4eb8caf | 48025 | failed/content | 3 | write > checks | motion still: a scene stands still > 5 s (too few scenes for the narration) | 2026-12-16T18:13
74d64273ff32 | 48057 | failed/transient | 3 | write > proofread | agy answered nothing: $HOME unset under systemd (proofread held) | 2026-12-15T20:11
1c70e0647d6c | 47903 | failed/content | 1 | write > parse | malformed story JSON read as its say-map: no scenes | 2026-12-16T02:13
878c5be6a179 | 48078 | failed/content | 1 | write > checks | Georgian/number rules: K12 K14 K16 K17 K20 KE N2 (quotes, Latin letters, numbers not in the sources) | 2026-12-16T08:15
9d259b1b2c84 | 47872 | failed/content | 1 | write > checks | motion still: a scene stands still > 5 s (too few scenes for the narration) | 2026-12-16T02:14
6a57f4fc403a | 48130 | failed/transient | 3 | write > proofread | agy answered nothing: $HOME unset under systemd (proofread held) | 2026-12-16T22:11
ffd1fc93a620 | 48098 | failed/content | 1 | write > checks | motion still: a scene stands still > 5 s (too few scenes for the narration) | 2026-12-16T04:14
1c9c53490ccd | 47926 | failed/content | 1 | write > checks | motion still: a scene stands still > 5 s (too few scenes for the narration) | 2026-12-16T20:15
131cf12210d9 | 48225 | failed/content | 1 | write > checks | Georgian/number rules: K12 K14 K16 K17 K20 KE N2 (quotes, Latin letters, numbers not in the sources) | 2026-12-15T22:14
3bbb140ddd6c | 48134 | failed/content | 1 | write > checks | Georgian/number rules: K12 K14 K16 K17 K20 KE N2 (quotes, Latin letters, numbers not in the sources) | 2026-12-15T22:17
be2a4f391cea | 48049 | failed/transient | 3 | write > proofread | agy answered nothing: $HOME unset under systemd (proofread held) | 2026-12-17T02:12
04783b93ac36 | 48425 | failed/content | 1 | write > checks | motion still: a scene stands still > 5 s (too few scenes for the narration) | 2026-12-16T10:14
b54f56b096a4 | 48436 | failed/content | 1 | write > checks | N5 sensitive story (minor), found after 5 model calls | 2026-12-16T10:17
583169df73ff | 48366 | failed/transient | 3 | write > model call | writer HTTP 429 + NVIDIA fallback failed (timeout/429/503) | 2026-12-16T16:13
7356652d7d33 | 48460 | failed/transient | 3 | write > proofread | agy answered nothing: $HOME unset under systemd (proofread held) | 2026-12-17T04:12
afd2504d28ce | 48449 | failed/transient | 3 | write > model call | writer HTTP 429 + NVIDIA fallback failed (timeout/429/503) | 2026-12-16T16:14
0ad9a37cde93 | 48422 | failed/content | 1 | write > checks | motion still: a scene stands still > 5 s (too few scenes for the narration) | 2026-12-17T04:13
24a456a3e7dc | 149452 | failed/content | 1 | write > checks | style 'flap' in the crime family | 2026-12-17T17:53

## causes of the failed and held jobs

cause | jobs
--- | ---
motion still: a scene stands still > 5 s (too few scenes for the narration) | 10
agy answered nothing: $HOME unset under systemd (proofread held) | 5
Georgian/number rules: K12 K14 K16 K17 K20 KE N2 (quotes, Latin letters, numbers not in the sources) | 4
malformed story JSON read as its say-map: no scenes | 3
writer HTTP 429 + NVIDIA fallback failed (timeout/429/503) | 2
layout probe after render (text past its box) + length below the window | 1
on-screen text longer than the slot (items/titles/labels) | 1
N5 sensitive story (minor), found after 5 model calls | 1
style 'flap' in the crime family | 1

## queued, never attempted (attempts = 0)

never attempted: 109; older than 18 h at measurement: 99; fresh: 10

batch (queued at) | jobs still never attempted | priorities
--- | --- | ---
2026-12-15T06h | 4 | [6, 3, 2, 1]
2026-12-15T08h | 8 | [8, 7, 6, 5, 4, 3, 2, 1]
2026-12-15T10h | 8 | [8, 7, 6, 5, 4, 3, 2, 1]
2026-12-15T12h | 8 | [8, 7, 6, 5, 4, 3, 2, 1]
2026-12-15T14h | 8 | [8, 7, 6, 5, 4, 3, 2, 1]
2026-12-15T16h | 8 | [8, 7, 6, 5, 4, 3, 2, 1]
2026-12-15T18h | 8 | [8, 7, 6, 5, 4, 3, 2, 1]
2026-12-15T20h | 8 | [8, 7, 6, 5, 4, 3, 2, 1]
2026-12-15T22h | 8 | [8, 7, 6, 5, 4, 3, 2, 1]
2026-12-16T02h | 1 | [2]
2026-12-16T06h | 4 | [4, 3, 2, 1]
2026-12-16T08h | 8 | [8, 7, 6, 5, 4, 3, 2, 1]
2026-12-16T10h | 8 | [8, 7, 6, 5, 4, 3, 2, 1]
2026-12-16T12h | 8 | [8, 7, 6, 5, 4, 3, 2, 1]
2026-12-16T14h | 1 | [1]
2026-12-16T18h | 1 | [1]
2026-12-17T17h | 10 | [10, 9, 8, 7, 6, 5, 4, 3, 2, 1]

the next 6 the OLD claim order (priority desc, oldest first) would have taken:
- 104e730cd5ec ref 149730 priority 10 queued 2026-12-17T17:52Z (0 h old)
- eb7a89297725 ref 149520 priority 9 queued 2026-12-17T17:52Z (0 h old)
- af95b2f6e41d ref 47759 priority 8 queued 2026-12-15T08:11Z (58 h old)
- b1d71b709b19 ref 47884 priority 8 queued 2026-12-15T10:11Z (56 h old)
- fbef49344378 ref 47797 priority 8 queued 2026-12-15T12:11Z (54 h old)
- b1ef9c923684 ref 47987 priority 8 queued 2026-12-15T14:11Z (52 h old)

attempted jobs since the window: 30; attempts in total: 48; ticks in the window: about 30
