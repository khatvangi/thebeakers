"""reference implementation of the layered two-way mapping protein <-> raga melody.

reads nothing but the JSON under export/ and the unchanged 1D coder export/pitch/reference.py.  standard library only.

    python reference_layered.py            # recompute every example in export/examples.json, print PASS or FAIL

the pitch line is the 1D coder's, untouched, and carries the sequence.  break, duration class and ornament class of the
same notes carry SS3, burial, torsion class, contact number and 3Di.  the scheme is written out in DECODER_LAYERED.md.
every interval is held in exact integers: a distribution is 65536 equal parts, and nested intervals are python ints.
"""
import bisect
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
EXPORT = HERE / 'export'
sys.dont_write_bytecode = True
sys.path.insert(0, str(EXPORT / 'pitch'))
import reference as r1d  # noqa: E402  the 1D coder, byte for byte the file of final/export

T = 65536                                           # parts of every distribution
LAYERS = ['ss3', 'rsa3', 'torsion', 'cn4', 'tdi']   # order of coding
GIVEN = dict(ss3=['aa'], rsa3=['ss3', 'aa'], torsion=['rsa3', 'ss3', 'aa'], cn4=['torsion', 'rsa3', 'ss3', 'aa'],
             tdi=['cn4', 'torsion', 'rsa3', 'ss3', 'aa'])          # latest layer first; contexts are added in this order
SIZE = dict(aa=20, ss3=3, rsa3=3, torsion=6, cn4=4, tdi=21)
NDUR, NORN, NPOS = 4, 3, 20                         # duration classes, ornament classes, capped phrase position
DELAY = 0                   # V1, the kept variant: a residue's structure is resolved inside its own notes
DELAY_V2 = 2                # V2, the running coder: a structure may lag this many residues behind its own notes
M64 = (1 << 64) - 1


# ---------------------------------------------------------------- integer distributions

def quantize(p):
    """probabilities -> integers >= 1 that sum to T; the remainder goes to the first largest entry."""
    s = 0.0
    for x in p:
        s += x
    f = [max(1, int(x / s * T)) for x in p]
    f[p.index(max(p))] += T - sum(f)
    return f


class Layout:
    """outcomes along [0, T) by decreasing frequency, ties by index, one running sum."""

    def __init__(self, f):
        self.f = f
        self.order = sorted(range(len(f)), key=lambda i: (-f[i], i))
        self.lo, self.edge, c = [0] * len(f), [], 0
        for i in self.order:
            self.lo[i] = c
            self.edge.append(c)
            c += f[i]
        assert c == T
        self.bits = [-math.log2(x / T) for x in f]

    def at(self, t):
        """the outcome whose slot holds the integer t, 0 <= t < T."""
        return self.order[bisect.bisect_right(self.edge, t) - 1]


# ---------------------------------------------------------------- the raga's free note properties

class Free:
    """per raga: break | notes so far in the phrase, duration | pitch class and previous duration, ornament | pitch class
    and duration.  `brk[n-1]`, `dur[pc][prev]` (prev = 4 at a phrase start) and `orn[pc][dur]` are integer rows."""

    def __init__(self, doc, notes):
        self.doc = doc
        self.pc = [v % 12 for v in notes]
        self.brk = [Layout(r) for r in doc['break']]
        self.dur = [[Layout(r) for r in x] for x in doc['duration']]
        self.orn = [[Layout(r) for r in x] for x in doc['ornament']]


class Walk:
    """the three choices of each note, in order, with their contexts.  pick(layout, property) supplies the outcome."""

    def __init__(self, free):
        self.free, self.n, self.prev = free, 0, NDUR

    def note(self, v, pick):
        F, pc = self.free, self.free.pc[v]
        b = 0
        if self.n:                                  # the first note of the melody has no break choice
            b = pick(F.brk[min(self.n, NPOS) - 1], 0)
        if b or not self.n:
            self.n, self.prev = 0, NDUR
        d = pick(F.dur[pc][self.prev], 1)
        o = pick(F.orn[pc][d], 2)
        self.n += 1
        self.prev = d
        return (b, d, o)


# ---------------------------------------------------------------- the family's structural model

def power(x, e):
    """x**e for e in {0, .25, .5, .75, 1}, by square roots, which every IEEE machine rounds alike."""
    r = math.sqrt(x)
    return {0.0: 1.0, 0.25: math.sqrt(r), 0.5: r, 0.75: r * math.sqrt(r), 1.0: x}[e]


class Struct:
    """P(state | column, own previous state, residue, earlier layers), from counts.

    generic(L, level, key) -> counts of the layer's states in the context made of the previous state and the first
    level-1 entries of GIVEN[L] (level 0: no context), or None;  column(L, k) -> counts at match column k, or None.
    """

    def __init__(self, generic, column, exponents, levels):
        self.generic, self.column, self.exponents, self.levels, self.memo = generic, column, exponents, levels, {}

    def probs(self, L, k, prev, ctx):
        K = SIZE[L]
        m = 0.5 * K
        P, key, uni = [1.0 / K] * K, 0, None
        for lev in range(self.levels[L] + 1):
            if lev == 1:
                key = prev
            elif lev > 1:
                key = key * SIZE[GIVEN[L][lev - 2]] + ctx[lev - 2]
            c = self.generic(L, lev, key)
            if c is not None:                       # an unseen context leaves the shorter one's estimate
                t = sum(c) + m
                P = [(x + m * p) / t for x, p in zip(c, P)]
            if lev == 0:
                uni = P
        if k >= 0:                                  # an insert residue has no column: the generic chain alone
            c = self.column(L, k)
            c = c if c is not None else [0] * K
            t = sum(c) + m
            a, b = self.exponents[L]
            P = [g * power((x + m * g) / t / g, a) * power(p / g, b) for g, x, p in zip(uni, c, P)]
        return P

    def layout(self, L, k, prev, st):
        """st: the residue's states so far, {'aa': .., 'ss3': .., ...}."""
        ctx = tuple(st[e] for e in GIVEN[L][:self.levels[L] - 1])
        q = (L, k, prev, ctx)
        if q not in self.memo:
            self.memo[q] = Layout(quantize(self.probs(L, k, prev, ctx)))
        return self.memo[q]


def previous(states, i, L, breaks):
    """own previous state of layer L, or the 'none' index at the start of an unbroken stretch."""
    return SIZE[L] if breaks[i] else states[i - 1][L]


def structLayouts(sm, res, columns, breaks, states, i, layers=LAYERS):
    """the layouts faced by residue i, in coding order, when all its states are known."""
    st, out = {'aa': res[i]}, []
    for L in layers:
        out.append(sm.layout(L, columns[i], previous(states, i, L, breaks), st))
        st[L] = states[i][L]
    return out


# ---------------------------------------------------------------- filler for notes that carry nothing

def filler(sym, k, q):
    """16 pseudo-random bits for property q of note k of symbol sym (splitmix64)."""
    z = (((sym << 12) + (k << 2) + q + 1) * 0x9E3779B97F4A7C15) & M64
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
    return (z ^ (z >> 31)) >> 48


# ---------------------------------------------------------------- protein -> melody

class Writer:
    """the running coder: a queue of residues, each a slot [a, b) and the nested interval [lo, hi) over one denominator."""

    def __init__(self, fill):
        self.queue, self.fill, self.sym, self.k, self.bits, self.used = [], fill, 0, 0, 0.0, 0.0

    def pick(self, lay, q):
        if not self.queue:
            j = lay.at(filler(self.sym, self.k, q) if self.fill == 'hash' else T // 2)
            self.bits += lay.bits[j]
            return j
        h = self.queue[0]
        _i, a, b, lo, hi = h
        u, v = max(a, lo), min(b, hi)
        j = lay.at(((u + v - 2 * lo) * T) // (2 * (hi - lo)))           # the midpoint rule, in integers
        w = hi - lo
        a, b, lo = a * T, b * T, lo * T + w * lay.lo[j]
        hi = lo + w * lay.f[j]
        h[1:] = [a, b, lo, hi]
        if a <= lo and hi <= b:
            self.queue.pop(0)
        self.bits += lay.bits[j]
        self.used += lay.bits[j]
        return j


def slotOf(layouts, states, layers=LAYERS):
    """joint slot [a, b) of a residue's states over the denominator T**len(layers)."""
    a, w, D = 0, 1, 1
    for lay, L in zip(layouts, layers):
        a, w, D = a * T + w * lay.lo[states[L]], w * lay.f[states[L]], D * T
    return a, a + w, D


def groups(stream, per):
    """[(residue index or None, [pitch notes])] per symbol of the 1D stream."""
    return [(None if e[0] == 'del' else e[2] if e[0] == 'col' else e[1], [v for ph in p for v in ph])
            for e, p in zip(stream, per)]


def encodeLayered(raga, fam, free, sm, res, columns, breaks, states, delay=DELAY, fill='hash', layers=LAYERS, sym=None):
    """notes = [pitch index, break, duration class, ornament class, appended flag]."""
    if sym is None:
        e = r1d.encodeDomain(raga, fam, res, columns)
        sym = groups(r1d.symbolStream(columns, fam.M), e['phrases'])
    W, walk, out, carry = Writer(fill), Walk(free), [], []
    per, done = [], []                              # per symbol: first note, notes, appended, bits chosen, bits that carry
    last = max([s for s, (i, _n) in enumerate(sym) if i is not None], default=-1)
    for s, (i, pitch) in enumerate(sym):
        W.sym, W.k, W.bits, W.used, at, extra = s, 0, 0.0, 0.0, len(out), 0
        if i is not None:
            a, b, D = slotOf(structLayouts(sm, res, columns, breaks, states, i, layers), states[i], layers)
            W.queue.append([i, a, b, 0, D])
        for v in pitch:
            u = W.used
            out.append((v,) + walk.note(v, W.pick) + (0,))
            carry.append(W.used > u)                        # did any of this note's three choices carry a structure?
            W.k += 1
        # a residue may lag at most `delay` residues; whatever is left after the last symbol is flushed as well
        while W.queue and ((i is not None and W.queue[0][0] <= i - delay) or s == len(sym) - 1):
            u = W.used
            out.append((pitch[-1],) + walk.note(pitch[-1], W.pick) + (1,))      # repeat the note just sung
            carry.append(W.used > u)
            W.k += 1
            extra += 1
        per.append(dict(residue=i, at=at, notes=len(out) - at, appended=extra, bits=W.bits, used=W.used,
                        carry=carry[at:]))
    return out, per


# ---------------------------------------------------------------- melody -> protein

class Reader:
    """one residue being decoded: the structural prefix [A, B) over DS, and the melody interval [lo, hi) over DM.

    the two live on different denominators and are compared by cross-multiplication, so every test is exact.
    """

    def __init__(self, i, aa):
        self.i, self.st = i, {'aa': aa}
        self.A, self.B, self.DS, self.lo, self.hi, self.DM = 0, 1, 1, 0, 1, 1

    def pick(self, lay, x):
        w = self.hi - self.lo
        self.lo = self.lo * T + w * lay.lo[x]
        self.hi = self.lo + w * lay.f[x]
        self.DM *= T

    def resolve(self, sm, columns, breaks, states, layers):
        """commit every layer whose slot now holds the whole melody interval.  true when the residue is finished."""
        while len(self.st) <= len(layers):
            L = layers[len(self.st) - 1]
            q = sm.layout(L, columns[self.i], previous(states, self.i, L, breaks), self.st)
            o = q.at((self.lo * self.DS - self.A * self.DM) * T // (self.DM * (self.B - self.A)))
            a = self.A * T + (self.B - self.A) * q.lo[o]
            b = a + (self.B - self.A) * q.f[o]
            if self.hi * self.DS * T > b * self.DM:
                return False                        # the interval still straddles two outcomes of this layer
            self.A, self.B, self.DS = a, b, self.DS * T
            self.st[L] = o
        return True


def decodeLayered(raga, fam, free, sm, notes, columns, breaks, delay=DELAY, layers=LAYERS):
    """notes = [(pitch, break, duration, ornament), ...].  returns (1D outcomes, residues, states per residue).

    the pitch line is the melody with its repeats removed, decoded by the unchanged 1D decoder; the structural layers come
    out of the break, duration and ornament of the same notes.
    """
    line = [n[0] for j, n in enumerate(notes) if j == 0 or n[0] != notes[j - 1][0]]
    outs = r1d.decodeDomain(raga, fam, line, columns)
    res = [k for k in outs if k != r1d.DEL]
    sym = groups(r1d.symbolStream(columns, fam.M), r1d.encodeDomain(raga, fam, res, columns)['phrases'])
    walk, j, queue, states = Walk(free), 0, [], [None] * len(res)

    def pick(lay, q, given):
        if queue:
            queue[0].pick(lay, given[q])
            if queue[0].resolve(sm, columns, breaks, states, layers):
                states[queue[0].i] = queue[0].st
                queue.pop(0)
        return given[q]

    for i, pitch in sym:
        if i is not None:
            queue.append(Reader(i, res[i]))
        n = len(pitch)
        while j < len(notes) and (n > 0 or notes[j][0] == notes[j - 1][0]):
            given = notes[j][1:4]
            walk.note(notes[j][0], lambda lay, q: pick(lay, q, given))
            n, j = n - 1, j + 1
    if j != len(notes) or queue:
        raise RuntimeError(f'melody and alignment path do not fit ({j} of {len(notes)} notes, {len(queue)} residues open)')
    return outs, res, states


# ---------------------------------------------------------------- performance -> protein with structure

def readRecording(raga, fam, free, sm, notes, layers=LAYERS):
    """one note per match column: pitch -> residue as the 1D direction B, (break, duration, ornament) -> states by the
    midpoint of the note's joint interval.  notes = [(pitch, break, duration, ornament)]."""
    state, col, walk, out = raga.start, 0, Walk(free), []
    prot = []
    for n in notes:
        a, b = r1d.intervals(raga.noteDist(state))
        mid = 0.5 * (a[n[0]] + b[n[0]])
        A, B = r1d.intervals(fam.column(col))
        aa = next(x for x in range(21) if A[x] <= mid < B[x])
        iv = [0, 1, 1]

        def pick(lay, q):
            x, w = n[1 + q], iv[1] - iv[0]
            iv[0], iv[2] = iv[0] * T + w * lay.lo[x], iv[2] * T
            iv[1] = iv[0] + w * lay.f[x]
            return x
        walk.note(n[0], pick)
        if aa == r1d.DEL:
            prot.append(None)
        else:
            x, D = iv[0] + iv[1], 2 * iv[2]         # the midpoint x / D, kept exact
            st = {'aa': aa}
            for L in layers:
                before = prot[-1] if prot else None
                q = sm.layout(L, col, SIZE[L] if before is None else before[L], st)
                o = q.at(x * T // D)
                st[L] = o
                x, D = x * T - D * q.lo[o], D * q.f[o]
            prot.append(st)
        state, col = n[0], col + 1
        if col == fam.M:
            out.append(prot)
            prot, col = [], 0
    if prot:
        out.append(prot)                            # the last one may stop before the end of the profile
    return out


# ---------------------------------------------------------------- loading the export

class Export:
    """the exported model files.  one file per layer and context level; a row that is not in the file leaves the shorter
    context's estimate standing, which is what the pruning relies on."""

    def __init__(self, root=EXPORT):
        self.root = pathlib.Path(root)
        self.tables, self.levels = {}, {}
        for L in LAYERS:
            tab = {}
            for p in sorted((self.root / 'generic').glob(f'gen_{L}_*.json')):
                d = json.loads(p.read_text())
                assert d['given'] == GIVEN[L][:len(d['given'])]
                self.levels[L] = len(d['given']) + 1
                tab[d['level']] = {int(k): sparse(v, SIZE[L]) for k, v in d['rows'].items()}
            self.tables[L] = tab

    def struct(self, pfam):
        d = json.loads((self.root / 'families' / f'{pfam}.json').read_text())
        cols = {L: [sparse(c, SIZE[L]) for c in d['columns'][L]] for L in LAYERS}
        return Struct(lambda L, lev, key: self.tables[L].get(lev, {}).get(key), lambda L, k: cols[L][k],
                      {L: tuple(v) for L, v in d['exponents'].items()}, self.levels)

    def raga(self, name):
        R = r1d.loadRaga(name, self.root / 'pitch')
        return R, Free(json.loads((self.root / 'ragas' / f'{name}.json').read_text()), R.notes)

    def family(self, pfam):
        return r1d.loadFamily(pfam, self.root / 'pitch')


def sparse(cells, K):
    """[state, count, state, count, ...] -> a dense row of K counts."""
    c = [0] * K
    for x in range(0, len(cells), 2):
        c[cells[x]] = cells[x + 1]
    return c


def statesFrom(strings):
    """{'ss3': [..], ..} of state indices per layer -> one dict per residue."""
    n = len(strings['ss3'])
    return [{L: strings[L][i] for L in LAYERS} for i in range(n)]


def checkExamples(root=EXPORT):
    X = Export(root)
    ex = json.loads((pathlib.Path(root) / 'examples.json').read_text())
    bad, lines = 0, []
    for e in ex['protein_to_melody']:
        (R, F), P, S = X.raga(e['raga']), X.family(e['pfam']), X.struct(e['pfam'])
        res, st = [r1d.AA.index(c) for c in e['sequence']], statesFrom(e['states'])
        out, per = encodeLayered(R, P, F, S, res, e['columns'], e['chain_breaks'], st, e['delay'])
        same = [list(n) for n in out] == e['notes']
        bits = [[y.bits[st[i][L]] for L, y in zip(LAYERS, structLayouts(S, res, e['columns'], e['chain_breaks'], st, i))]
                for i in range(len(res))]
        same = same and all(abs(x - y) < 5e-4 for p, q in zip(bits, e['structure_surprisal_bits']) for x, y in zip(p, q))
        _o, r2, s2 = decodeLayered(R, P, F, S, [n[:4] for n in e['notes']], e['columns'], e['chain_breaks'], e['delay'])
        exact = r2 == res and all(a[L] == b[L] for a, b in zip(s2, st) for L in LAYERS)
        bad += not (same and exact)
        lines.append(f"protein->melody {e['domain']:8s} {e['pfam']} -> {e['raga']:10s} {'reproduced' if same else 'MISMATCH'}, "
                     f"sequence and five layers {'exact' if exact else 'BROKEN'}")
    for e in ex['recording_to_protein']:
        (R, F), P, S = X.raga(e['raga']), X.family(e['pfam']), X.struct(e['pfam'])
        got = [[None if s is None else [s[k] for k in ['aa'] + LAYERS] for s in p] for p in readRecording(R, P, F, S, e['notes'])]
        bad += got != e['proteins']
        lines.append(f"recording->protein {e['recording']} {e['raga']} -> {e['pfam']} {'reproduced' if got == e['proteins'] else 'MISMATCH'}")
    return bad == 0 and bool(lines), lines


if __name__ == '__main__':
    ok, report = checkExamples(sys.argv[1] if len(sys.argv) > 1 else EXPORT)
    print('\n'.join(report))
    print('PASS' if ok else 'FAIL')
    sys.exit(0 if ok else 1)
