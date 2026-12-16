"""reference implementation of the two-way protein <-> raga mapping, from the exported files only.

Reads nothing but the JSON in this directory (ragas/, families/, examples.json).  Pure standard
library.  Run it to reproduce every example in examples.json:

    python reference.py            # checks examples.json, prints PASS or FAIL
    python reference.py --help     # the same, with the public functions listed

The algorithm, in words, is in DECODER.md; this file is the executable version of it and the two
must agree.  Everything is written with plain floats in a fixed order of operations, because the
encoder's stop test and the decoder's stop test have to see bit-identical interval edges.
"""
import bisect
import json
import math
import pathlib
import sys

AA = 'ACDEFGHIKLMNPQRSTVWY'
OUTCOMES = list(AA) + ['-']                  # 21 outcomes of a match column, '-' = deletion
DEL = 20
FLOOR = 1e-4                                 # probability restored for an outcome not in the file
MAX_PHRASES = 64                             # safety limit; 2 are enough in practice

HERE = pathlib.Path(__file__).resolve().parent


# ---------------------------------------------------------------- the coordinate

def intervals(p):
    """cumulative-probability interval of every outcome of the distribution p.

    outcomes are laid out along [0, 1) in DECREASING probability, ties broken by outcome index.
    returns (a, b) indexed by outcome.  the last slot is closed at exactly 1.0 so that floating
    point drift in the cumulative sum cannot leave a gap at the top.
    """
    order = sorted(range(len(p)), key=lambda i: (-p[i], i))
    a = [0.0] * len(p)
    b = [0.0] * len(p)
    c = 0.0
    for i in order:
        a[i] = c
        c = c + p[i]
        b[i] = c
    b[order[-1]] = 1.0
    return a, b


def findContaining(a, b, lo, hi):
    """the first outcome whose slot [a_k, b_k) contains the whole of [lo, hi), or -1."""
    for k in range(len(a)):
        if a[k] <= lo and hi <= b[k]:
            return k
    return -1


def surprisalOf(a, b, k):
    """width of outcome k's slot in bits."""
    w = b[k] - a[k]
    return -math.log2(w) if w > 0 else float('inf')


# ---------------------------------------------------------------- the protein side

class Family:
    """one exported Pfam family: the match-column distributions and what is derived from them."""

    def __init__(self, doc):
        self.doc = doc
        self.pfam = doc['pfam']
        self.name = doc['name']
        self.M = len(doc['columns'])
        self._col = {}
        self._ins = None

    def column(self, k):
        """the 21 outcome probabilities of match column k, floor restored and renormalised.

        an outcome missing from the file had a probability at or below FLOOR; it is restored as
        FLOOR, so that every residue can be coded at every column.  the sum is taken in outcome
        order (A..Y then '-') and nothing is re-ordered.
        """
        if k not in self._col:
            d = self.doc['columns'][k]['p']
            v = [float(d.get(o, FLOOR)) for o in OUTCOMES]
            s = 0.0
            for x in v:
                s += x
            self._col[k] = [x / s for x in v]
        return self._col[k]

    def insert(self):
        """distribution of an insert residue: the column-average composition over the 20 residues.

        an insert residue sits at no column, so nothing in the family constrains it.  the family
        file carries no separate background, so the average of its own columns is used; it is
        computed column by column in order and renormalised over the 20 residues.
        """
        if self._ins is None:
            tot = [0.0] * 20
            for k in range(self.M):
                p = self.column(k)
                for i in range(20):
                    tot[i] += p[i]
            s = 0.0
            for x in tot:
                s += x
            self._ins = [x / s for x in tot]
        return self._ins


def symbolStream(columns, M):
    """the symbols one domain spends, in order, from its alignment path.

    `columns` has one entry per residue: the match column it occupies, or -1 for an insert
    residue.  every match column the domain skips is a deletion and is spent as well, so the
    stream is the walk over all M columns with the insert residues in their places:

      ('col', k, i)  residue i of the domain sits at match column k
      ('del', k)     the domain has no residue at match column k
      ('ins', i)     residue i is an insert residue, attached after the column just walked

    the stream is what the decoder is given.  it fixes where the inserts are and which columns
    carry a residue at all; what the melody carries is WHICH residue, and whether a column that
    the stream walks is a deletion.
    """
    out, k = [], 0
    for i, c in enumerate(columns):
        if c >= 0:
            while k < c:
                out.append(('del', k))
                k += 1
            out.append(('col', c, i))
            k = c + 1
        else:
            out.append(('ins', i))
    while k < M:
        out.append(('del', k))
        k += 1
    return out


def streamDists(fam, stream):
    """the distribution faced at every symbol of the stream."""
    return [fam.insert() if e[0] == 'ins' else fam.column(e[1]) for e in stream]


def streamOutcomes(stream, residues):
    """the outcome actually taken at every symbol: a residue index, or DEL at a deletion."""
    out = []
    for e in stream:
        out.append(DEL if e[0] == 'del' else residues[e[2] if e[0] == 'col' else e[1]])
    return out


# ---------------------------------------------------------------- the raga side

class Raga:
    """one exported raga: the phrase trees as intervals, and a trie over the same phrases."""

    def __init__(self, doc):
        self.doc = doc
        self.raga = doc['raga']
        self.tradition = doc['tradition']
        self.notes = doc['notes']
        self.start = doc['start']
        self.lo, self.hi, self.phrase, self.last = {}, {}, {}, {}
        self.child, self.leaf = {}, {}
        self.root = {}
        nid = 0
        for s in sorted(int(x) for x in doc['trees']):
            lv = doc['trees'][str(s)]
            tot = 0.0
            for _ph, p in lv:
                tot += p
            a, b, c = [], [], 0.0
            for _ph, p in lv:
                a.append(c / tot)
                c = c + p
                b.append(c / tot)
            if b:
                b[-1] = 1.0
            self.lo[s], self.hi[s] = a, b
            self.phrase[s] = [list(ph) for ph, _p in lv]
            self.last[s] = [int(ph[-1]) for ph, _p in lv]
            self.root[s] = nid
            nid += 1
            for j, ph in enumerate(self.phrase[s]):
                node = self.root[s]
                for step in ph:
                    key = (node, int(step))
                    if key not in self.child:
                        self.child[key] = nid
                        nid += 1
                    node = self.child[key]
                self.leaf[node] = (s, j)
        self._nd = {}

    def noteDist(self, s):
        """one-step distribution over the raga's notes at state s.

        the exported trees are a complete parse of the chain's walks from s, so the probability
        of the next note is the total probability of the leaves whose phrase starts with it.
        a note that no surviving leaf starts with is given FLOOR, exactly as a missing column
        outcome is, so that every note of the raga can be coded.
        """
        if s not in self._nd:
            tot = [0.0] * len(self.notes)
            for ph, p in self.doc['trees'][str(s)]:
                tot[int(ph[0])] += p
            v = [x if x > FLOOR else FLOOR for x in tot]
            z = 0.0
            for x in v:
                z += x
            self._nd[s] = [x / z for x in v]
        return self._nd[s]


def encodeSymbol(raga, state, a, b):
    """emit phrases from `state` until the nested interval lies inside [a, b).

    at every step the midpoint of the part of [a, b) not yet resolved is found, expressed
    relative to the nested interval, and the leaf whose slot contains it is emitted; the nested
    interval is then narrowed to that leaf's slot and the current note becomes the leaf's last
    note.  at least one phrase is always emitted.  returns (list of (state, leaf), new state).
    """
    lo, hi = 0.0, 1.0
    out = []
    for _ in range(MAX_PHRASES):
        u, v = (a if a > lo else lo), (b if b < hi else hi)
        mid = 0.5 * (u + v)
        rel = (mid - lo) / (hi - lo)
        en = raga.hi[state]
        j = bisect.bisect_right(en, rel)
        if j < 0:
            j = 0
        if j > len(en) - 1:
            j = len(en) - 1
        nlo = lo + (hi - lo) * raga.lo[state][j]
        nhi = lo + (hi - lo) * en[j]
        out.append((state, j))
        lo, hi, state = nlo, nhi, raga.last[state][j]
        if a <= lo and hi <= b:
            return out, state
    raise RuntimeError(f'interval [{a}, {b}) not resolved in {MAX_PHRASES} phrases')


def encodeDomain(raga, fam, residues, columns, start=None):
    """protein -> raga.  one domain as a melody, restarting the coder at every symbol."""
    stream = symbolStream(columns, fam.M)
    dists = streamDists(fam, stream)
    outs = streamOutcomes(stream, residues)
    state = raga.start if start is None else start
    notes, per, sbits, mbits = [], [], [], []
    for p, k in zip(dists, outs):
        a, b = intervals(p)
        leaves, state = encodeSymbol(raga, state, a[k], b[k])
        ph = [list(raga.phrase[s][j]) for s, j in leaves]
        bits = 0.0
        for s, j in leaves:
            bits += -math.log2(raga.hi[s][j] - raga.lo[s][j])
        per.append(ph)
        for x in ph:
            notes.extend(x)
        sbits.append(surprisalOf(a, b, k))
        mbits.append(bits)
    return dict(stream=[e[0] for e in stream], notes=notes, phrases=per,
                surprisal_bits=sbits, melody_bits=mbits, state=state,
                residue_surprisal_bits=[s for e, s in zip(stream, sbits) if e[0] != 'del'])


def decodeDomain(raga, fam, notes, columns, start=None):
    """raga -> protein, the exact inverse of encodeDomain: the melody and the path, nothing else."""
    stream = symbolStream(columns, fam.M)
    dists = streamDists(fam, stream)
    state = raga.start if start is None else start
    out = []
    i = 0
    if not dists:
        return out
    a, b = intervals(dists[0])
    lo, hi = 0.0, 1.0
    node = raga.root[state]
    for v in notes:
        key = (node, int(v))
        if key not in raga.child:
            raise RuntimeError(f'note {v} is not a continuation of the melody at this point')
        node = raga.child[key]
        if node not in raga.leaf:
            continue                                  # still inside a phrase
        s, j = raga.leaf[node]
        nlo = lo + (hi - lo) * raga.lo[s][j]
        nhi = lo + (hi - lo) * raga.hi[s][j]
        lo, hi, state = nlo, nhi, raga.last[s][j]
        node = raga.root[state]
        k = findContaining(a, b, lo, hi)
        if k >= 0:
            out.append(k)
            i += 1
            if i >= len(dists):
                return out
            a, b = intervals(dists[i])
            lo, hi = 0.0, 1.0
    return out


def ragaToProtein(raga, fam, note_indices, start=None):
    """raga -> protein in the other sense: one note per match column, a new protein at the end."""
    state = raga.start if start is None else start
    sbits, outs, cur = [], [], []
    seqs, gapped = [], []
    for v in note_indices:
        p = raga.noteDist(state)
        a, b = intervals(p)
        av, bv = a[int(v)], b[int(v)]
        sbits.append(surprisalOf(a, b, int(v)))
        k = len(cur)
        A, B = intervals(fam.column(k))
        mid = 0.5 * (av + bv)
        j = next(x for x in range(21) if A[x] <= mid < B[x])
        cur.append(j)
        state = int(v)
        if len(cur) == fam.M:
            seqs.append(''.join(AA[x] for x in cur if x != DEL))
            gapped.append(''.join('-' if x == DEL else AA[x] for x in cur))
            outs.append(cur)
            cur = []
    return dict(note_surprisal_bits=sbits, decoded=seqs, decoded_with_gaps=gapped,
                notes_left_over=len(cur))


# ---------------------------------------------------------------- loading and self-check

def loadRaga(name, root=HERE):
    return Raga(json.loads((pathlib.Path(root) / 'ragas' / f'{name}.json').read_text()))


def loadFamily(pfam, root=HERE):
    return Family(json.loads((pathlib.Path(root) / 'families' / f'{pfam}.json').read_text()))


def checkExamples(root=HERE):
    """recompute every example in examples.json from the exported models.  returns (ok, report)."""
    root = pathlib.Path(root)
    ex = json.loads((root / 'examples.json').read_text())
    bad, lines = 0, []
    for e in ex['protein_to_raga']:
        raga, fam = loadRaga(e['raga'], root), loadFamily(e['pfam'], root)
        res = [AA.index(c) for c in e['sequence']]
        got = encodeDomain(raga, fam, res, e['columns'])
        same = (got['residue_surprisal_bits'] == e['residue_surprisal_bits']
                and got['notes'] == e['notes'] and got['phrases'] == e['phrases']
                and got['melody_bits'] == e['melody_bits'])
        back = decodeDomain(raga, fam, got['notes'], e['columns'])
        exact = (''.join(AA[k] for k in back if k != DEL) == e['sequence'])
        bad += (not same) or (not exact)
        lines.append(f"protein->raga {e['domain']:24s} {e['pfam']} -> {e['raga']:12s} "
                     f"{'reproduced' if same else 'MISMATCH'}, round trip "
                     f"{'exact' if exact else 'BROKEN'}")
    for e in ex['raga_to_protein']:
        raga, fam = loadRaga(e['raga'], root), loadFamily(e['pfam'], root)
        got = ragaToProtein(raga, fam, e['notes'])
        same = (got['note_surprisal_bits'] == e['note_surprisal_bits']
                and got['decoded'] == e['decoded']
                and got['decoded_with_gaps'] == e['decoded_with_gaps'])
        bad += not same
        lines.append(f"raga->protein {e['recording']:10s} {e['raga']:12s} -> {e['pfam']} "
                     f"{'reproduced' if same else 'MISMATCH'}")
    return bad == 0, lines


if __name__ == '__main__':
    if '--help' in sys.argv:
        print(__doc__)
        print('public functions: intervals, encodeSymbol, encodeDomain, decodeDomain, '
              'ragaToProtein, symbolStream, Family.column, Family.insert, Raga.noteDist')
    ok, report = checkExamples(HERE if len(sys.argv) < 2 or sys.argv[1].startswith('--')
                               else sys.argv[1])
    for line in report:
        print(line)
    print('PASS' if ok else 'FAIL')
    sys.exit(0 if ok else 1)
