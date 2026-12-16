# DECODER.md — the mapping, both ways, exactly

Everything a browser needs to turn a protein domain into a raga melody and a melody back into a
protein, using only the JSON files beside this one. `reference.py` is the executable version of
this document; if the two ever disagree, `reference.py` is what produced `examples.json` and the
bug is here.

The whole thing rests on one idea. An identity model — a Pfam family, a raga — gives at every step
a probability distribution over what can come next. Sort the outcomes by decreasing probability.
The outcome actually used then occupies an interval `[a, b)` of cumulative probability, and
`-log2(b - a)` is how surprising it was. The interval says nothing about the alphabet, so a
protein's intervals can be replayed through a raga's model and the other way round.

---

## 0. The files

```
ragas/<Name>.json     {"raga","tradition","notes","start","trees":{state: [[phrase, prob], ...]}}
families/<PF>.json    {"pfam","name","clan","consensus","columns":[{"p":{...},"H":...}],"members":[...]}
examples.json         four worked protein -> raga and two raga -> protein
manifest.json         every file, its size, and what it was built from
```

* `notes` — the raga's octave-resolved notes as semitones from Sa (0 = middle Sa, 12 = Sa above,
  -5 = Pa below). A **state** and a **note index** are the same thing: an index into `notes`.
* `start` — the state the coder starts on (middle Sa).
* `trees[s]` — the phrase tree at state `s`, a list of `[phrase, prob]`. A **phrase** is a list of
  note indices, the notes played *after* the current one. `prob` is rounded to 4 decimals and the
  list is already sorted by decreasing `prob`.
* `columns[k].p` — the probabilities of the 21 outcomes of match column `k`: the 20 residues
  `A C D E F G H I K L M N P Q R S T V W Y` and `-` for a deletion. **Outcomes at or below 1e-4
  were dropped from the file.** `columns[k].H` is the column's entropy in bits over the 20
  residues.

### Restoring a column (do this before anything else)

```
FLOOR = 1e-4
OUTCOMES = ["A","C","D","E","F","G","H","I","K","L","M","N","P","Q","R","S","T","V","W","Y","-"]

function columnDist(fam, k):
    v = []
    for o in OUTCOMES:                      # this exact order, always
        v.push(fam.columns[k].p[o] ?? FLOOR)
    s = 0;  for x in v: s = s + x           # summed in this order
    return v.map(x => x / s)
```

The floor is why pruning is lossless: a cell that was written as `0.0001` and a cell that was
dropped are restored to the same number. Never skip the renormalisation — the file's values do not
sum to 1.

### Restoring a phrase tree

```
function treeDist(raga, s):
    leaves = raga.trees[String(s)]
    tot = 0;  for [ph, p] in leaves: tot = tot + p
    lo = [], hi = [], c = 0
    for [ph, p] in leaves:
        lo.push(c / tot);  c = c + p;  hi.push(c / tot)
    hi[hi.length - 1] = 1.0                 # close the last slot exactly
    return {lo, hi, phrase: leaves.map(l => l[0]),
            last: leaves.map(l => l[0][l[0].length - 1])}
```

Keep the leaves in **file order**. Do not re-sort them: the file order is the interval layout, and
the encoder and the decoder must lay the leaves out identically.

### The insert distribution

An insert residue sits at no column, so nothing in the family constrains it. The family file
carries no separate background, so use the average of its own columns, over the 20 residues only:

```
function insertDist(fam):
    tot = new Array(20).fill(0)
    for k in 0 .. fam.columns.length - 1:
        p = columnDist(fam, k)
        for i in 0 .. 19: tot[i] = tot[i] + p[i]
    s = 0; for x in tot: s = s + x
    return tot.map(x => x / s)
```

---

## 1. Intervals, ordering and ties

```
function intervals(p):                      # p has n entries, sums to 1
    order = [0 .. n-1] sorted by (-p[i], i)  # decreasing probability, TIES BY OUTCOME INDEX
    a = new Array(n), b = new Array(n)
    c = 0
    for i in order:
        a[i] = c;  c = c + p[i];  b[i] = c
    b[order[order.length - 1]] = 1.0        # the last slot absorbs floating-point drift
    return {a, b}
```

Three rules that are not negotiable:

1. **Decreasing probability, ties by outcome index.** `A` before `C` before `D` … and `-` last
   among equals, because it is outcome 20.
2. **One running cumulative sum.** Do not compute `a[k]` as "the sum of the probabilities above
   `k`" in a separate pass. A partial sum and a running sum of the same numbers differ in the last
   bit, and then the encoder's stop test and the decoder's stop test disagree on an edge that
   falls exactly on a boundary. This cost ten domains their exact round trip once already.
3. **The top slot is closed at exactly 1.0.**

Surprisal of outcome `k` is `-log2(b[k] - a[k])`.

---

## 2. Protein → raga

Input: a family, a raga, the domain's residues, and its alignment path. Output: a melody.

### 2.1 The symbol stream

`columns[i]` is the match column residue `i` occupies, or `-1` if it is an insert residue. The
domain spends one symbol on every match column it walks — including the ones it has no residue at,
which are deletions — plus one per insert residue:

```
function symbolStream(columns, M):
    out = [];  k = 0
    for i, c in columns:
        if c >= 0:
            while k < c:  out.push(["del", k]);  k = k + 1
            out.push(["col", c, i]);  k = c + 1
        else:
            out.push(["ins", i])
    while k < M:  out.push(["del", k]);  k = k + 1
    return out
```

The distribution at a symbol is `columnDist(fam, k)` for `col` and `del`, and `insertDist(fam)` for
`ins`. The outcome taken is the residue index at `col` and `ins`, and `20` (the `-` outcome) at
`del`.

The decoder is given this stream. So the melody carries **which residue** sits at each column and
**whether a walked column is a deletion**; it does not carry where the insert residues sit.

### 2.2 Emitting the phrases of one symbol

The coder is **restarted at every symbol**. `[a, b)` is the symbol's slot; `[lo, hi)` is the nested
interval the melody has pinned down so far, and starts at `[0, 1)`.

```
function encodeSymbol(raga, state, a, b):
    lo = 0.0;  hi = 1.0;  out = []
    repeat at most 64 times:
        u = max(a, lo);  v = min(b, hi)     # the part of [a, b) still to be resolved
        mid = 0.5 * (u + v)                 # THE MIDPOINT RULE
        rel = (mid - lo) / (hi - lo)        # the midpoint inside the nested interval
        T = treeDist(raga, state)
        j = number of entries of T.hi that are <= rel     # upper bound, i.e. bisect_right
        clamp j into [0, T.hi.length - 1]
        nlo = lo + (hi - lo) * T.lo[j]
        nhi = lo + (hi - lo) * T.hi[j]
        out.push([state, j])                # the phrase T.phrase[j], played from `state`
        lo = nlo;  hi = nhi
        state = T.last[j]                   # THE CURRENT NOTE ADVANCES to the phrase's last note
        if a <= lo and hi <= b:  return {leaves: out, state}   # STOP
    error "interval not resolved in 64 phrases"
```

* **When the phrases of a symbol stop.** As soon as the nested interval lies wholly inside the
  symbol's slot. Nothing else ends a symbol — not a note count, not a phrase count. Because the
  stop condition is "inside one outcome's slot", the stream is self-synchronising: the decoder
  knows where a symbol ends without being told, and a change at one symbol cannot run away down
  the melody.
* **At least one phrase is always emitted**, even for a residue the column expects: the test is
  made after the first phrase.
* **How the current note advances.** The state becomes the last note of the phrase just played. A
  phrase does not contain the current note, so a phrase `[7, 9]` played from state `4` means "from
  the note `notes[4]`, play `notes[7]` then `notes[9]`", and the new state is `9`.
* In practice one phrase is enough for 99.7% of symbols (a 240-leaf tree carries about 7.4 bits and
  a residue needs about 2.8), and two for nearly all the rest.

### 2.3 The whole domain

```
function encodeDomain(raga, fam, residues, columns):
    stream = symbolStream(columns, fam.columns.length)
    state = raga.start;  notes = [];  perSymbol = []
    for e in stream:
        p  = (e[0] == "ins") ? insertDist(fam) : columnDist(fam, e[1])
        k  = (e[0] == "del") ? 20 : residues[e[0] == "col" ? e[2] : e[1]]
        iv = intervals(p)
        {leaves, state} = encodeSymbol(raga, state, iv.a[k], iv.b[k])
        for [s, j] in leaves:  notes.push(...raga.trees[String(s)][j][0])
        perSymbol.push({phrases: leaves, surprisal: -log2(iv.b[k] - iv.a[k])})
    return {notes, perSymbol, state}
```

`notes` is a list of note indices; `raga.notes[index]` is the semitone above (or below) the tonic,
so a note sounds at `tonicHz * 2^(semitone / 12)` once the demo picks a tonic. Nothing in the
export fixes a tonic: a raga is written relative to Sa.

---

## 3. Raga → protein, direction A: decoding a melody back to the domain

Input: the melody (note indices), the same family and raga, and the same alignment path. Output:
the outcome at every symbol — the residues and the deletion pattern.

Build a trie over the phrases of each state once:

```
for each state s:
    root[s] = new node
    for j, phrase in trees[s]:
        node = root[s]
        for step in phrase:  node = child(node, step)   # creating nodes as needed
        leaf[node] = [s, j]
```

Tunstall trees are prefix-free inside a state, so no node is both a leaf and an inner node.

```
function decodeDomain(raga, fam, notes, columns):
    stream = symbolStream(columns, fam.columns.length)
    dists  = stream.map(distribution of that symbol)     # as in 2.3
    state = raga.start;  i = 0;  out = []
    iv = intervals(dists[0]);  lo = 0.0;  hi = 1.0;  node = root[state]
    for v in notes:
        if child(node, v) does not exist:  error "note is not a continuation here"
        node = child(node, v)
        if node is not a leaf:  continue                 # still inside a phrase
        [s, j] = leaf[node]
        T = treeDist(raga, s)
        lo' = lo + (hi - lo) * T.lo[j]
        hi' = lo + (hi - lo) * T.hi[j]
        lo = lo';  hi = hi';  state = T.last[j];  node = root[state]
        k = first outcome with iv.a[k] <= lo and hi <= iv.b[k]    # -1 if none
        if k >= 0:
            out.push(k)                                  # a residue, or 20 for a deletion
            i = i + 1
            if i == dists.length:  return out
            iv = intervals(dists[i]);  lo = 0.0;  hi = 1.0
    return out
```

The sequence is `out` with the `20`s removed, mapped through `OUTCOMES`. The deletion pattern is
where the `20`s fell.

**Checked:** on 200 benchmark domains, encode then decode using only these files recovers the
residues and the deletion pattern exactly, 200 of 200 — including 183 domains coded against a
family that is not their own, where every residue lands in a narrow interval and the melody has to
work much harder (9.1 notes per residue against 3.0 in their own family). Alter any one note of a
melody and the decode either stops with "not a continuation" or returns a different sequence; it
never silently agrees.

---

## 4. Raga → protein, direction B: a performance read as a protein

Input: a real recording's notes, folded to the raga's own notes (fold a note to the nearest kept
note of the same pitch class, drop a note whose pitch class the raga never uses, and merge
consecutive repeats). Output: one residue per match column.

The note's own interval comes from the raga's one-step distribution at the current state. The
exported trees are a complete parse of the chain's walks, so that distribution is the total
probability of the leaves whose phrase *starts* with each note:

```
function noteDist(raga, s):
    tot = new Array(raga.notes.length).fill(0)
    for [ph, p] in raga.trees[String(s)]:  tot[ph[0]] = tot[ph[0]] + p
    v = tot.map(x => x > FLOOR ? x : FLOOR)   # the same floor as a missing column outcome
    z = 0; for x in v: z = z + x
    return v.map(x => x / z)
```

```
function ragaToProtein(raga, fam, noteIndices):
    state = raga.start;  cur = [];  proteins = []
    for v in noteIndices:
        iv  = intervals(noteDist(raga, state))
        mid = 0.5 * (iv.a[v] + iv.b[v])          # the midpoint of the note's own slot
        k   = cur.length                          # the next match column
        jv  = intervals(columnDist(fam, k))
        j   = the outcome with jv.a[j] <= mid < jv.b[j]
        cur.push(j)
        state = v                                 # the current note is simply the note just sung
        if cur.length == fam.columns.length:
            proteins.push(cur);  cur = []         # at the end of the profile a new protein starts
    return proteins
```

One note per column, residues read off `OUTCOMES`, `-` meaning the decoded protein skips that
column. A note the chain cannot reach from the current note costs the floor, about 13.3 bits; in
the two worked examples that is 19 and 26 of 300 notes, mostly at phrase boundaries, and the mean
is about 3.5 bits per note.

What comes out is a draw from the family profile steered by the performance. It has no coupling
between columns — the profile has none — so nothing that depends on a pair of positions can
survive. That is the honest ceiling of this direction and it is not a rounding artefact.

---

## 5. Reimplementation checklist

1. `columnDist` restores the 1e-4 floor for missing outcomes and renormalises, always in the
   `OUTCOMES` order.
2. `intervals` sorts by decreasing probability with ties by outcome index, uses one running
   cumulative sum, and closes the last slot at 1.0.
3. `encodeSymbol` uses the midpoint of `[max(a, lo), min(b, hi))`, expressed relative to the nested
   interval, and an upper-bound (`bisect_right`) search on the leaf cumulative edges.
4. The current note becomes the phrase's last note, in both directions.
5. A symbol ends only when `a <= lo and hi <= b`.
6. Deletions are coded as outcome 20 of the column they skip; insert residues are coded with the
   column-average composition; the path, not the melody, says where the inserts are.
7. Phrase trees are read in file order.
8. JavaScript's `Number` is IEEE-754 double, the same as Python's float, so the arithmetic above
   reproduces `reference.py` bit for bit provided the order of operations is kept. Do not use
   `Math.fround`, and do not pre-sum anything.
