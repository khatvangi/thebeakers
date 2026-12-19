# DECODER_LAYERED.md — the layered mapping, both ways, exactly

A protein domain becomes one melody. The **pitch line** is the melody of `../final/export/DECODER.md`, note for
note, and carries the residues. The **break, duration class and ornament class** of those same notes carry five
structural layers: secondary structure (SS3), burial (RSA3), torsion class, contact number and the 3Di letter.
Nothing else is added — no extra voice, no register change. Register is deliberately left alone: the pitch coder's
notes are octave-resolved, so moving a note by an octave would break the 1D decode.

`reference_layered.py` is the executable version of this file and reads only `export/`. If the two disagree,
`reference_layered.py` is what produced `export/examples.json`.

The principle is the one the 1D mapping already uses, applied once more. A structural state is never *assigned* a
duration or an ornament. It is recorded only by **how expected it is** — an interval of cumulative probability under
the family-aware model of that layer — and that interval is then replayed through the raga's own distributions over
the properties a raga leaves nearly free. A state typical for the family column is sung with the durations and
ornaments typical for that raga on those notes; an unusual state is sung with unusual ones.

---

## 0. The files

```
pitch/                      the 1D mapping, unchanged: reference.py, ragas/<Name>.json, families/<PF>.json
ragas/<Name>.json           {"raga","tradition","break":[[..]],"duration":[[[..]]],"ornament":[[[..]]],
                             "duration_classes","ornament_classes","median_note_s","duration_ratio","pause_s"}
families/<PF>.json          {"pfam","name","M","exponents":{layer:[a,b]},"columns":{layer:[[state,count,...]]},
                             "consensus_ss3":[..]}
generic/gen_<layer>_<k>.json {"layer","level","given":[..],"rows":{context: [state,count,...]}}
examples.json               6 protein -> melody and 2 recording -> protein
manifest.json               every file, its size, and what was pruned out of it
```

Every count row is sparse: `[state, count, state, count, ...]`, states not listed have count 0.

### The quantum

Every distribution used by the layered coder is turned into **65536 integer parts** before anything else happens:

```
T = 65536
function quantize(p):                       # p need not be normalised
    s = sum(p)
    f = p.map(x => max(1, floor(x / s * T)))
    f[index of the largest entry of p] += T - sum(f)    # the remainder lands on one entry
    return f                                # every entry >= 1, sum exactly T
```

That `max(1, ...)` is the floor: no outcome is ever unreachable, so any state can be coded at any column. The 1D
coder restores its floor as `1e-4` and renormalises; here the floor is `1/65536` and is built into the quantisation.

Integers, not floats, because the layered coder nests five distributions inside one melody interval. The encoder's
stop test and the decoder's stop test then compare **the same rationals**, and the warning in `DECODER.md` about
partial sums differing in the last bit cannot bite.

### The layout of a distribution

```
function layout(f):                         # f from quantize
    order = [0 .. n-1] sorted by (-f[i], i) # DECREASING count, TIES BY STATE INDEX
    lo = new Array(n);  edge = [];  c = 0
    for i in order:  lo[i] = c;  edge.push(c);  c += f[i]
    assert c == T
    return {f, lo, order, edge}
function at(layout, t):                     # the state whose slot holds integer t, 0 <= t < T
    return layout.order[bisect_right(layout.edge, t) - 1]
```

Decreasing probability, ties by index, one running cumulative sum, the top slot closed exactly — the same three
rules as `DECODER.md` §1, with "exactly" now free because the sum is of integers. The surprisal of state `k` is
`-log2(f[k] / T)`.

---

## 1. The two models

### 1.1 The raga's free properties

Estimated per raga from `mlayers/tables/note_layers.parquet` with the project's shrinkage
(`counts + 0.5 * K * parent`, parent = the same table with one context dropped, then the tradition, then uniform):

| property | states | context | file field |
|---|---|---|---|
| break before this note | 2 (no / yes) | notes already sung in the current phrase, capped at 20 | `break[n-1]` |
| duration class | 4 (`<0.5`, `0.5-1`, `1-2`, `>2` of the recording's median note) | pitch class of this note, duration class of the previous note (4 = phrase start) | `duration[pc][prev]` |
| ornament class | 3 (steady, glide, oscillation; `other` folded into steady) | pitch class, duration class of this note | `ornament[pc][d]` |

The three choices of a note are made in that order, and the duration context is the previous note's duration, so the
properties form a chain. `median_note_s`, `duration_ratio` (median realised ratio per class) and `pause_s` (median
silence before a phrase) turn the classes back into time for playback; they are decoration, not part of the code.

```
class Walk:                                 # replayed identically by encoder and decoder
    n = 0;  prev = 4                        # notes sung in this phrase, previous duration class
    function note(v, pick):                 # v = pitch index; pick(layout, q) -> state
        b = 0
        if n > 0:  b = pick(break[min(n, 20) - 1], 0)      # the melody's first note has no break choice
        if b or n == 0:  n = 0;  prev = 4
        d = pick(duration[pitchClass(v)][prev], 1)
        o = pick(ornament[pitchClass(v)][d], 2)
        n = n + 1;  prev = d
        return (b, d, o)
```

### 1.2 The family's structural models

Per layer, in this fixed order: **SS3, RSA3, torsion class, contact number, 3Di**. Layer `L` is modelled given the
residue, the earlier layers, and its own previous state — the `layers3` estimator, rebuilt in this order:

```
GIVEN = {ss3: [aa], rsa3: [ss3, aa], torsion: [rsa3, ss3, aa],
         cn4: [torsion, rsa3, ss3, aa], tdi: [cn4, torsion, rsa3, ss3, aa]}   # latest layer first
```

```
function probs(L, k, prev, ctx):            # k = match column, or -1 for an insert residue
    K = |states of L|;  m = 0.5 * K
    P = uniform(K);  key = 0
    for level in 0 .. |GIVEN[L]| + 1:
        if level == 1:  key = prev                              # prev = K means "start of a stretch"
        if level >  1:  key = key * |states of GIVEN[L][level-2]| + ctx[level-2]
        c = generic[L][level][key]                              # absent -> keep the shorter context's estimate
        if c exists:  P = (c[i] + m * P[i]) / (sum(c) + m)
        if level == 0:  uni = P                                 # the unigram, the product's reference point
    if k >= 0:
        c = column[L][k]                                        # the family's own column counts
        prof = (c[i] + m * uni[i]) / (sum(c) + m)
        P = uni[i] * (prof[i] / uni[i])^a * (P[i] / uni[i])^b    # a, b from families[].exponents[L]
    return P                                                     # quantize() normalises
```

`a` and `b` come off the 5x5 grid of `layers3` and are always a multiple of 0.25, so the powers are computed with
square roots only (`x^0.75 = sqrt(x) * sqrt(sqrt(x))`), which every IEEE machine rounds the same way. An insert
residue sits at no column and is coded by the generic chain alone, as in `layers3`.

**Own previous state.** `prev` is the state of layer `L` at the previous *residue* of the domain (insert residues
included, deletions are not residues); at the first residue, and after a chain break, it is the extra index `K`.
The chain-break flags are given to the decoder along with the alignment path.

### 1.3 The joint slot of one residue

The five layers are nested, not multiplied out: layer 2's layout depends on layer 1's state. So a residue's joint
slot is a five-digit number in base `T`:

```
function slotOf(residue):
    a = 0;  w = 1;  D = 1
    for L in [ss3, rsa3, torsion, cn4, tdi]:
        lay = layout(quantize(probs(L, column, prev(L), states so far)))
        a = a * T + w * lay.lo[state[L]];  w = w * lay.f[state[L]];  D = D * T
    return [a, a + w) over the denominator D = T^5
```

Its width in bits is the sum of the five layers' surprisals; on the test sample that is **4.24 bits per residue**.

---

## 2. Protein → melody

The pitch line is produced exactly as `DECODER.md` §2 says, and is not touched. Group it by symbol:

```
function groups(columns, fam, residues):
    e = encodeDomain(raga, fam, residues, columns)               # the unchanged 1D coder
    return zip(symbolStream(columns, fam.M), e.phrases)
         . map((sym, ph) => [residue index of sym or none, concat(ph)])
```

One queue, one walk:

```
function encodeLayered(residues, columns, breaks, states, delay):
    queue = [];  walk = new Walk();  out = []
    for s, [i, pitch] in groups(...):
        if i exists:  queue.push({residue: i, a, b, lo: 0, hi: D})       # from slotOf(i)
        k = 0
        for v in pitch:
            out.push([v, ...walk.note(v, (lay, q) => pick(queue, lay, s, k, q)), 0])
            k = k + 1
        while queue not empty and ((i exists and queue[0].residue <= i - delay) or s is the last symbol):
            out.push([last pitch note, ...walk.note(same note, pick), 1])   # AN APPENDED NOTE
            k = k + 1
    return out                                   # [pitch index, break, duration class, ornament class, appended]

function pick(queue, lay, s, k, q):
    if queue is empty:                           # nothing to carry: a deterministic filler, see 2.2
        return at(lay, filler(s, k, q))
    h = queue[0]
    u = max(h.a, h.lo);  v = min(h.b, h.hi)      # the part of the slot still to be resolved
    j = at(lay, floor((u + v - 2 * h.lo) * T / (2 * (h.hi - h.lo))))       # THE MIDPOINT RULE, in integers
    w = h.hi - h.lo
    h.a *= T;  h.b *= T;  h.lo = h.lo * T + w * lay.lo[j];  h.hi = h.lo + w * lay.f[j]
    if h.a <= h.lo and h.hi <= h.b:  queue.shift()                         # the residue is finished
    return j
```

Everything the 1D coder's stop rule says carries over: the residue is finished as soon as the nested interval lies
wholly inside its slot, nothing else ends it, and the stream is therefore self-synchronising.

### 2.1 The two variants

* **V1, `delay = 0`.** The coder is restarted at every residue: a residue's five states are resolved inside the
  break/duration/ornament choices of its own notes. When those notes cannot hold them, notes are appended until
  they can.
* **V2, `delay = 2`.** One running coder over the whole domain. A residue may lag at most `delay` residues behind
  its own notes, borrowing the choices of the following residues' notes; only when it would fall further behind are
  notes appended. Whatever is still open at the last symbol is flushed the same way.

Both are exact. V1 is the more local of the two and is the default; V2 costs about fifteen times fewer appended
notes. The measurements are in `../science/arrow_20261214/layered/LAYERED.md`.

### 2.2 Appended notes, and why a repeat is safe

An appended note is **the note just sung, sung again**. The pitch decoder removes it before doing anything:

```
line = notes.filter((n, j) => j == 0 or n.pitch != notes[j-1].pitch)
```

This is lossless because **the pitch coder never emits two equal consecutive notes**. Checked against the exported
phrase trees themselves: over the ten ragas, of 45,969 (state, phrase) pairs, **zero** contain a repeat — including
across the boundary, since no phrase from state `s` has `s` as its first note. `ragamodel` merges repeats inside a
phrase before the chain is built, and the chain therefore has no `s -> s` transition for the Tunstall trees to
parse. So a repeat can only be an appended note, and removing every repeat leaves the 1D melody untouched.

An appended note is a real note: it has its own break, duration and ornament, and those carry the structure that
did not fit. In performance it is a re-articulation of the same pitch.

### 2.3 The filler

A symbol with nothing to carry — a deletion, or a residue that finished mid-symbol — still has notes, and those
notes still need a duration and an ornament. They are drawn deterministically from the raga's own tables by
splitmix64 on `(symbol index, note index within the symbol, property)`:

```
function filler(s, k, q):
    z = ((s << 12) + (k << 2) + q + 1) * 0x9E3779B97F4A7C15   mod 2^64
    z = (z xor (z >> 30)) * 0xBF58476D1CE4E5B9                mod 2^64
    z = (z xor (z >> 27)) * 0x94D049BB133111EB                mod 2^64
    return (z xor (z >> 31)) >> 48                            # 16 bits, i.e. a point in [0, T)
```

The decoder never has to reproduce it: it knows from the queue that those notes carry nothing and ignores them.
A demo may replace the filler with anything it likes — a real draw, a performer's choice — without breaking the
decode. Nothing in this file depends on its value.

---

## 3. Melody → protein

Input: the melody as `(pitch, break, duration, ornament)` per note, the alignment path, and the chain-break flags.

```
function decodeLayered(notes, columns, breaks, delay):
    line = notes with the repeats removed              # section 2.2
    outcomes = decodeDomain(raga, fam, line.pitch, columns)        # THE UNCHANGED 1D DECODER
    residues = outcomes without the deletions
    sym = groups(columns, fam, residues)               # the same grouping, from the residues just decoded
    queue = [];  walk = new Walk();  states = []
    j = 0
    for [i, pitch] in sym:
        if i exists:  queue.push(new Reader(i, residues[i]))
        n = |pitch|
        while j < |notes| and (n > 0 or notes[j].pitch == notes[j-1].pitch):     # the symbol's notes, then its appended ones
            walk.note(notes[j].pitch, (lay, q) => {
                if queue not empty:
                    queue[0].narrow(lay, notes[j][q])
                    if queue[0].resolve():  states[queue[0].residue] = queue[0].st;  queue.shift()
                return notes[j][q] })
            n = n - 1;  j = j + 1
    if j != |notes| or queue not empty:  error "melody and path do not fit"
    return (outcomes, residues, states)
```

The sequence comes out of the 1D decoder first. Only then are the structural layers read, because the layouts need
the residue, and the earlier residues' states, to be known.

```
class Reader:                   # one residue being decoded
    A = 0;  B = 1;  DS = 1      # the structural prefix already committed, over DS
    lo = 0;  hi = 1;  DM = 1    # the melody's nested interval, over DM
    st = {aa: the residue}

    function narrow(lay, x):
        w = hi - lo
        lo = lo * T + w * lay.lo[x];  hi = lo + w * lay.f[x];  DM = DM * T

    function resolve():                            # commit every layer that is now unambiguous
        while |st| <= 5:
            q = layout for layer |st| given st, the column and the previous state
            o = at(q, floor((lo * DS - A * DM) * T / (DM * (B - A))))     # where lo falls inside [A, B)
            a = A * T + (B - A) * q.lo[o];  b = a + (B - A) * q.f[o]
            if hi * DS * T > b * DM:  return false                        # still straddles two states
            A = a;  B = b;  DS = DS * T;  st[layer] = o
        return true                                                      # all five layers are out
```

The two intervals live on different denominators and are compared by cross-multiplication, so every test is exact.
A layer is committed exactly when the melody interval lies wholly inside one of its states' slots, which is the same
condition the encoder stops on; that is why encode and decode agree.

**Checked:** 200 held-out domains x 10 ragas x both variants = 4,000 codings. The sequence and all five structural
layers come back exactly, 4,000 of 4,000, from these files alone.

---

## 4. A performance read as a protein, with structure

The 1D direction B, with the free properties read as structure. Fold the recording's notes to the raga's own notes
(nearest kept note of the same pitch class; drop a note whose pitch class the raga never uses) and drop the repeats
the folding makes, the first note of a run keeping its duration, ornament and break.

```
function readRecording(notes):
    state = raga.start;  col = 0;  walk = new Walk();  out = [];  prot = []
    for n in notes:
        iv  = intervals(noteDist(raga, state))        # DECODER.md section 4, unchanged
        mid = 0.5 * (iv.a[n.pitch] + iv.b[n.pitch])
        aa  = the outcome of columnDist(fam, col) whose slot contains mid
        lo = 0;  hi = 1;  D = 1                       # the joint interval of this note's free properties
        walk.note(n.pitch, (lay, q) => { w = hi - lo
                                         lo = lo * T + w * lay.lo[n[q]];  hi = lo + w * lay.f[n[q]];  D = D * T
                                         return n[q] })
        if aa is a deletion:  prot.push(null)
        else:
            x = lo + hi;  Dx = 2 * D                  # the MIDPOINT of the joint interval, kept exact
            st = {aa: aa}
            for L in [ss3, rsa3, torsion, cn4, tdi]:                     # the interval-midpoint rule
                q = layout for L at column col, previous state from prot's last entry
                o = at(q, floor(x * T / Dx));  st[L] = o
                x = x * T - Dx * q.lo[o];  Dx = Dx * q.f[o]
            prot.push(st)
        state = n.pitch;  col = col + 1
        if col == fam.M:  out.push(prot);  prot = [];  col = 0
    return out
```

What comes out is a draw from the family's own structural model steered by the performance — and the family's model
is most of it. The read strings have the family's secondary-structure content and the family's segment lengths
whichever recording is read; see `LAYERED.md` step 4 before reading anything into them.

---

## 5. Reimplementation checklist

1. `quantize` floors every outcome at 1 part in 65536 and puts the remainder on the largest entry; `layout` sorts
   by decreasing count with ties by state index and uses one running sum.
2. The layer order is SS3, RSA3, torsion, contact number, 3Di, and each layer's context is its own previous state
   first, then the earlier layers from the latest to the residue.
3. `prev` is the previous *residue's* state of that layer, `K` at a chain break; deletions are not residues.
4. The product of experts uses the family column and the generic chain against the unigram, with the family's two
   exponents, and square roots for the powers.
5. The midpoint rule is `floor((u + v - 2*lo) * T / (2*(hi - lo)))` on `[max(a, lo), min(b, hi))`.
6. A residue is finished only when `a <= lo and hi <= b`; a layer is committed only when the melody interval is
   inside one state's slot.
7. An appended note is a repeat of the note just sung; the pitch decoder drops every repeat before decoding.
8. Notes whose symbol carries nothing take the filler, and the decoder ignores them.
9. The pitch line, `pitch/reference.py` and every file under `pitch/` are the 1D mapping unchanged. Do not alter
   the octave of a note: the pitch states are octave-resolved and the 1D decode depends on it.
