#!/usr/bin/env python3
"""Extracts treasure chests, NPCs, save points, shops, examine spots, area
exits and field enemies for every field area of your own Eternal Sonata copy.

    python3 tools/extract_map_entities.py [--release 360|ps3] [--game-dir DIR]
                                          [--scripts-dir DIR] [--extracted DIR]
                                          [--eboot FILE] [--out FILE]

Writes pack/maps/<release>/entities.json and, next to it, events.json: per
area, `battles` (every encounter its script can start, field enemies and
story battles alike, for the enemy drops) and `gives` (constant item gives no
entity carries, such as a party member joining with gear). Both are
gitignored, being game derived. Run it once per release. The release is detected from --game-dir when not given.
The PS3 scripts use the same lib.e exports and natives for everything read
here, and its enemy table and names come from the decrypted EBOOT.elf
(--eboot) instead of default.xex. Positions are
in the space EternalSonataGetFieldPosition reports (x and z on the ground).

Every area is a cfdata/<id>.e script; the format is documented in
EternalSonataReprise/docs/script-vm-notes.md ("Field areas"). In short:
  * objects are made by lib.e exports 20049..20053 and placed by export 15;
  * native 1008 registers a table of 36 byte event records that bind an event
    (talk to object N, enter or examine hit volume 0x90nn) to a handler;
  * hit volumes live in the map model's NCLS chunk, entry points (0xA0nn) in
    its NLC2 chunk as loc_nn, both in 1/64 world units;
  * handlers are classified by the lib.e exports and natives they reach;
  * a field enemy (export 20050) has a touch record (type 13) whose handler
    calls export 20072 with an encounter drawn at random from a small table;
    encounter n is record n - 1 of the enemy table in default.xex, which
    names up to three enemies by 1-based name id, each in two forms (the
    second is its light or shadow change, labelled `first → second`). Its position is where the
    setup functions place it; it wanders from there. Without a readable
    default.xex the enemies are still listed, unnamed.

Decoding all areas in pure Python is slow, so the tool prefers, in order:
--extracted (a tree already decoded by unpack_e), scripts/unpack_e.exe into a
cache folder, then unpack_e.py.
"""
import argparse
import atexit
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import l10n  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
AREA_RE = re.compile(r"^([a-z]{3}\d\d)\.e$")

# lib.e exports (360 numbering) the classifier keys on.
SYM_POS = 15                  # (obj, x, y, z)
CREATE = {20049, 20050, 20051, 20052, 20053}  # (obj, model[, flag])
CREATE_ENEMY = 20050          # field enemy; touching it starts a battle
BATTLE = 20072                # (obj, encounter, ...)
BOSS = 20073                  # (encounter, battle map, ...): story battles
BOSS_TABLE = 20019            # story battle from a 36 byte record table, encounter at +0
NAT_RAND = 114                # (n) -> rand() % n, picks from an encounter table
SESSION = 20085               # score piece session
# Party members also speak in NPC handlers; never use them as an NPC's name.
PARTY = {'Allegretto', 'Beat', 'Polka', 'Viola', 'Falsetto', 'Salsa', 'March',
         'Jazz', 'Claves', 'Frederic', 'Crescendo', 'Serenade', 'Chopin'}
# Party characters standing in a room as NPCs use their own model (pcSLS_v1 is
# Salsa); their name never comes from the dialogue, where the party speaks too.
PARTY_MODELS = {'ALG': 'Allegretto', 'PLK': 'Polka', 'BET': 'Beat', 'CPN': 'Frederic',
                'VOL': 'Viola', 'SLS': 'Salsa', 'JRB': 'Jazz', 'FST': 'Falsetto',
                'CLV': 'Claves', 'CRS': 'Crescendo'}


def party_name(model):
    m = re.match(r'n?pc([A-Za-z]{3})_v\d', model or '')
    return PARTY_MODELS.get(m.group(1).upper()) if m else None


CREATE_CHEST = 20052          # (obj, model, opened flag)
OPEN_CHEST = 20080            # (obj, item, item name, flag)
GIVE_ITEM = 20081             # (item, item name, flag)
GIVE_GOLD = 20086             # (gold, flag)
INN = 20084
TALK = 20068                  # args[6] speaker name, args[7] line
BALLOON = 20067               # (obj, line, ...)
CHEST_HANDLER = 151           # record fn; args[0] = map callback
SAVE_HANDLER = 169            # record fn; args (obj, -1, save location)
SAVE_NEAR = 168
SPARKLE = 143                 # type 9 record; args (loc, radius, 0, flag)
SPARKLES = {SPARKLE, 144}     # 144 is 143 with sparkle style 2
EXAMINE = 155                 # args (hit, loc, angle, 0, callback)
EXAMINES = {EXAMINE, 156}     # 156 also checks the leader's distance
EXAMINE_HIT = 153             # args (callback, hit): examine with the hit second
FIXED = 64.0  # NCLS and NLC2 positions are i16 in 1/64 units, like the walk mesh
WARPS = {121,122, 123, 124, 20093, 20100}  # take an "XXX00.e" destination
NAT_TEXT = 219                # (btx, id) -> string
NAT_SHOP = 5012               # (shop id)
NAT_TABLE = 1008              # (records, count, 0)
NAT_SETPOS = 1036
NAT_ADD_ITEM = 5003           # (item, count): what 20081 does without the message

# (mnemonic width, operand kind) per opcode; kinds: p pointer, u/s ints,
# j relative jump, d f64. Mirrors scripts/e_disasm.py.
WIDTH = {}
for _op, (_w, _k) in {
    0x01: (1, 'u'), 0x02: (2, 'u'), 0x03: (4, 'u'), 0x04: (8, 'd'),
    0x05: (1, 'u'), 0x06: (2, 'u'), 0x07: (4, 'p'), 0x08: (4, 's'),
    0x09: (1, 's'), 0x0a: (4, 'p'), 0x0b: (4, 'p'), 0x0c: (4, 'p'),
    0x0d: (4, 'p'), 0x0e: (4, 'p'), 0x0f: (4, 'p'),
    0x26: (4, 'u'), 0x27: (1, 'u'), 0x4c: (1, 'u'), 0x54: (4, 's'), 0x5c: (4, 's'),
    0x74: (4, 'j'), 0x75: (4, 'j'), 0x76: (4, 'j'), 0x77: (1, 'j'),
    0x78: (1, 'j'), 0x79: (1, 'j'), 0x7a: (4, 'p'), 0x7b: (4, 'u'),
    0x7d: (4, 'p'), 0x7f: (4, 'u'), 0x80: (1, 'u'), 0x83: (4, 'u'),
    0x84: (1, 'u'), 0x87: (4, 'u'), 0x88: (1, 'u'), 0x89: (4, 'p'),
}.items():
    WIDTH[_op] = (_w, _k)
for _op in range(0x10, 0x1c):
    WIDTH[_op] = (4 if _op < 0x16 else 1, 's')
for _op in list(range(0x4d, 0x54)) + list(range(0x55, 0x5c)):
    WIDTH[_op] = (1, 'u' if _op in (0x4d, 0x52, 0x55, 0x5a) else 's')


PS3_ONLY_EXPORTS = {111, 173}     # natives 1108 and 1136; no 360 counterpart


def ps3_symbol(sym):
    """The 360 export id of a PS3 lib.e export, matched by body: the PS3
    inserts 111 and 173, so 112..172 are one higher and 174 two higher. PS3
    only exports get an id no 360 export has."""
    if sym in PS3_ONLY_EXPORTS:
        return 0x10000 + sym
    if 112 <= sym <= 172:
        return sym - 1
    return sym - 2 if sym == 174 else sym


def fail(msg):
    sys.exit(f"extract_map_entities: {msg}")


def f32(v):
    return struct.unpack('>f', struct.pack('>I', v & 0xffffffff))[0]


def clean(text, limit=160):
    text = re.sub(r"<[^>]*>", " ", text)
    text = re.sub(r"%[sd]", "...", text)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


# --- .e container --------------------------------------------------------

class Script:
    """A decoded .e: image bytecode, relocations, import table."""

    def __init__(self, data, ps3=False):
        self.d = d = data
        _m, _h, _t, _tot, imsz, reloc = struct.unpack('>6I', d[:24])
        self.ie = 0x18 + imsz
        o = self.ie + reloc
        lists = []
        for _ in range(2):
            n = struct.unpack_from('>I', d, o)[0]
            lists.append(set(struct.unpack_from('>%dI' % n, d, o + 4)))
            o += 4 + 4 * n
        self.la, self.lb = lists
        tabs = []
        for _ in range(4):
            n = struct.unpack_from('>I', d, o)[0]
            o += 4
            tabs.append([struct.unpack_from('>II', d, o + 8 * i) for i in range(n)])
            o += 8 * n
        # tabs[0] holds natives (identical on both releases), tabs[1] lib.e exports.
        self.imp = {off: sym for sym, off in tabs[0]}
        self.imp.update({off: ps3_symbol(sym) if ps3 else sym for sym, off in tabs[1]})
        self.insns = self._decode()
        self.at = {o: i for i, (o, _op, _a) in enumerate(self.insns)}

    def u32(self, o):
        return struct.unpack_from('>I', self.d, o)[0]

    def operand_ptr(self, a):
        """('s', symbol) | ('p', image offset) | ('b', file offset in bulk)."""
        if a in self.imp:
            return ('s', self.imp[a])
        v = self.u32(a)
        if a in self.lb:
            return ('b', self.ie + v)
        return ('p', v)

    def _decode(self):
        d, o, out = self.d, 0x18, []
        while o < self.ie:
            op = d[o]
            w, kind = WIDTH.get(op, (0, ''))
            a = o + 1
            if kind == 'p':
                arg = self.operand_ptr(a)
            elif kind == 'u':
                arg = int.from_bytes(d[a:a + w], 'big')
            elif kind == 's':
                arg = int.from_bytes(d[a:a + w], 'big', signed=True)
            elif kind == 'j':
                arg = a + int.from_bytes(d[a:a + w], 'big', signed=True)
            elif kind == 'd':
                arg = struct.unpack_from('>d', d, a)[0]
            else:
                arg = None
            out.append((o, op, arg))
            o = a + w
        return out

    def switch_targets(self, ins_addr, ptr):
        if ptr[0] not in ('b', 'p'):
            return []
        t = ptr[1]
        try:
            n = self.u32(t)
            if n > 4096:
                return []
            base = ins_addr + 1
            out = [base + struct.unpack_from('>i', self.d, t + 8 + 8 * i)[0] for i in range(n)]
            out.append(base + struct.unpack_from('>i', self.d, t + 4 + 8 * n)[0])
            return out
        except struct.error:
            return []


def simulate(sc):
    """One linear pass of abstract interpretation. Arguments are kept as
    ('c', u32) constants, pointers, ('L', slot) local addresses, ('arg', fp
    offset) or ('ret', target, args). Returns (calls, stores): calls maps a
    call site to (target, args, last pushed first); stores maps image or
    bulk addresses written with constants or pointers (record init code)."""
    calls, stores = {}, {}
    stack, acc, loc = [], None, {}
    insns = sc.insns
    for i, (o, op, arg) in enumerate(insns):
        if op in (0x7f, 0x80):
            stack, loc, acc = [], {}, None
        elif op in (0x01, 0x02, 0x03):
            acc = ('c', arg)
        elif op in (0x05, 0x06):
            acc = ('c', (-arg) & 0xffffffff)
        elif op == 0x07:
            acc = arg
        elif op in (0x08, 0x09):
            acc = ('L', arg)
        elif 0x10 <= op <= 0x1b:
            acc = loc.get(arg, ('arg', arg) if arg > 0 else None)
        elif op == 0x81:
            stack.append((acc, 4))
        elif op == 0x82:
            stack.append((acc, 8))
        elif op in (0x83, 0x84):
            stack.append((None, arg))
        elif op in (0x85, 0x86, 0x87, 0x88):
            nb = {0x85: 4, 0x86: 8}.get(op, arg)
            while nb > 0 and stack:
                nb -= stack.pop()[1]
        elif op in (0x22, 0x23, 0x24, 0x25, 0x26, 0x27):
            dst = stack.pop()[0] if stack else None
            if dst and dst[0] == 'L':
                loc[dst[1]] = acc if op < 0x26 else ('copy', acc)
            elif dst and dst[0] in ('p', 'b') and op == 0x24:
                stores[dst[1]] = acc
        elif 0x32 <= op <= 0x47 or 0x5d <= op <= 0x72:
            if stack:
                stack.pop()
            acc = None
        elif op in (0x7a, 0x7d):
            nb = 0
            if i + 1 < len(insns):
                _o2, op2, a2 = insns[i + 1]
                nb = {0x85: 4, 0x86: 8}.get(op2, a2 if op2 in (0x87, 0x88) else 0)
            args, k, tot = [], len(stack) - 1, 0
            while tot < nb and k >= 0:
                args.append(stack[k][0])
                tot += stack[k][1]
                k -= 1
            tgt = ('n', arg[1]) if op == 0x7d and arg[0] == 's' else arg
            calls[o] = (tgt, args)
            acc = ('ret', tgt, tuple(args))
        elif op in (0x7c, 0x00):
            stack, acc = [], None
        elif op in (0x74, 0x75, 0x76, 0x77, 0x78, 0x79, 0x89, 0x7e, 0x7b):
            pass
        else:
            acc = None
    return calls, stores


def reach(sc, start, depth=3):
    """Call sites reachable from image offset `start`, following jumps,
    switch arms and calls into the same image up to `depth` levels."""
    seen, sites = set(), []
    todo = [(start, 0)]
    while todo:
        addr, lvl = todo.pop()
        i = sc.at.get(addr)
        while i is not None and i < len(sc.insns):
            o, op, arg = sc.insns[i]
            if o in seen:
                break
            seen.add(o)
            if op in (0x7a, 0x7d):
                sites.append(o)
                if op == 0x7a and arg[0] == 'p' and lvl < depth:
                    todo.append((arg[1], lvl + 1))
            if op in (0x74, 0x77):
                todo.append((arg, lvl))
                break
            if op in (0x75, 0x76, 0x78, 0x79):
                todo.append((arg, lvl))
            if op == 0x89:
                todo.extend((t, lvl) for t in sc.switch_targets(o, arg))
                break
            if op in (0x7c, 0x00):
                break
            i += 1
    return sorted(sites)


# --- model chunks --------------------------------------------------------

def model_chunks(d, off):
    """Children of the NMDL inside the NOBJ/NMDL at file offset `off`."""
    for _ in range(4):
        tag = d[off:off + 4]
        if tag == b'NOBJ':
            off += 8
        elif tag == b'NPAD':
            off += struct.unpack_from('>I', d, off + 4)[0]
        elif tag == b'NMDL':
            break
        else:
            return None, {}
    else:
        return None, {}
    name = d[off + 16:off + 32].split(b'\0')[0].decode('latin1')
    end = off + struct.unpack_from('>I', d, off + 4)[0]
    o = off + (96 if struct.unpack_from('>H', d, off + 32)[0] & 2 else 64)
    chunks = {}
    while o + 8 <= end:
        tag = d[o:o + 4]
        size = struct.unpack_from('>I', d, o + 4)[0]
        if size < 8 or not re.match(rb'[A-Z0-9]{4}$', tag):
            break
        chunks.setdefault(tag.decode(), []).append((o, size))
        o += size
    return name, chunks


def hit_volumes(d, chunks):
    """NCLS: u16 groups[65] then u16 count and 48 byte shapes. Shapes past
    the last group end are hit volumes; byte 1 is n in event id 0x90nn."""
    hits = {}
    for o, size in chunks.get('NCLS', []):
        b = o + 8
        h = struct.unpack_from('>66H', d, b)
        n = h[65]
        if 132 + 48 * n != size - 8:
            continue
        for i in range(h[64], n):
            r = b + 132 + 48 * i
            _shape, num = d[r], d[r + 1]
            x, y, z = struct.unpack_from('>3h', d, r + 4)
            hits.setdefault(num, []).append((x / FIXED, y / FIXED, z / FIXED))
    return hits


def locators(d, chunks):
    """NLC2: 32 byte records, name[16] then s16 index, -1, x, y, z."""
    locs = {}
    for o, size in chunks.get('NLC2', []):
        for r in range(o + 8, o + size - 31, 32):
            name = d[r:r + 16].split(b'\0')[0].decode('latin1')
            idx, _m, x, y, z = struct.unpack_from('>5h', d, r + 16)
            if name.startswith('loc_'):
                locs[idx] = (x / FIXED, y / FIXED, z / FIXED)
    return locs


# --- area analysis -------------------------------------------------------

class Area:
    def __init__(self, area_id, data, btx_mod, lang, ps3=False):
        self.id = area_id
        self.d = data
        self.sc = Script(data, ps3)
        self.btx_mod = btx_mod
        self.lang = lang
        self._btx = {}
        self.calls, self.stores = simulate(self.sc)

    def text(self, v):
        """Resolve ('ret', native 219, (btx, id)) to a string."""
        if not (v and v[0] == 'ret' and v[1] == ('n', NAT_TEXT) and len(v[2]) >= 2):
            return None
        blob, sid = v[2][0], v[2][1]
        if not (blob and blob[0] == 'b' and sid and sid[0] == 'c'):
            return None
        langs = self._btx.get(blob[1])
        if langs is None:
            try:
                langs = self.btx_mod.parse_btx(self.d, blob[1])
            except Exception:
                langs = {}
            self._btx[blob[1]] = langs
        for lang in (self.lang, 'USA ', 'GBR '):
            raw = langs.get(lang, {}).get(sid[1])
            if raw is not None:
                en = clean(l10n.decode(self.btx_mod, raw, lang).replace('\\n', ' '))
                break
        else:
            return None
        tr = {}
        for code, lang in l10n.LANG.items():
            raw = langs.get(lang, {}).get(sid[1])
            if raw:
                # line breaks are literal "\\n" in the text; Japanese has no word spaces
                tr[code] = clean(l10n.decode(self.btx_mod, raw, lang).replace('\\n', '' if code == 'ja' else ' '))
        return l10n.L(en, tr)

    def string(self, v):
        if not v or v[0] != 'b':
            return None
        end = self.d.find(b'\0', v[1], v[1] + 64)
        return self.d[v[1]:end].decode('latin1') if end > 0 else None

    @staticmethod
    def const(v):
        return v[1] if v and v[0] == 'c' else None

    def records(self):
        out = []
        for _site, (tgt, args) in self.calls.items():
            if tgt != ('n', NAT_TABLE) or len(args) < 2:
                continue
            tab, cnt = args[0], self.const(args[1])
            if not tab or tab[0] != 'p' or cnt is None or cnt > 512:
                continue
            for k in range(cnt):
                a = tab[1] + 36 * k
                w = struct.unpack_from('>9I', self.d, a)
                if w[0] == 0:
                    continue
                fn = self.stores.get(a + 12) or (('p', w[3]) if w[3] else None)
                rargs = []
                for j in range(5):
                    v = self.stores.get(a + 16 + 4 * j)
                    rargs.append(v if v else ('c', w[4 + j]))
                out.append({'type': w[0], 'flags': w[1], 'hi': w[2] >> 16,
                            'lo': w[2] & 0xffff, 'fn': fn, 'args': rargs})
        return out

    def objects(self):
        """obj id -> {'model', 'creator', 'flag', 'pos': [..]}"""
        objs = {}
        for site in sorted(self.calls):
            tgt, args = self.calls[site]
            if tgt[0] == 's' and tgt[1] in CREATE and len(args) >= 2:
                oid = self.const(args[0])
                if oid is None:
                    continue
                name, _ = model_chunks(self.d, args[1][1]) if args[1] and args[1][0] == 'b' else (None, {})
                o = objs.setdefault(oid, {'model': None, 'creator': tgt[1], 'flag': None, 'pos': []})
                o['model'] = o['model'] or name
                o['creator'] = tgt[1]
                if tgt[1] == CREATE_CHEST and len(args) >= 3:
                    o['flag'] = self.const(args[2])
            elif tgt == ('s', SYM_POS) and len(args) >= 4:
                oid = self.const(args[0])
                xyz = [self.const(a) for a in args[1:4]]
                if oid is None or None in xyz:
                    continue
                p = tuple(round(f32(v), 3) for v in xyz)
                o = objs.setdefault(oid, {'model': None, 'creator': None, 'flag': None, 'pos': []})
                if p not in o['pos']:
                    o['pos'].append(p)
        return objs

    def map_model(self, objs):
        best = None
        for site in sorted(self.calls):
            tgt, args = self.calls[site]
            if tgt[0] == 's' and tgt[1] in CREATE and len(args) >= 2 and args[1] and args[1][0] == 'b':
                name, chunks = model_chunks(self.d, args[1][1])
                if 'NCLS' in chunks or 'NLC2' in chunks:
                    oid = self.const(args[0])
                    score = (name or '').lower() == self.id, oid == 3
                    if best is None or score > best[0]:
                        best = (score, oid, chunks)
        if not best:
            return {}, {}, (0.0, 0.0, 0.0)
        _s, oid, chunks = best
        origin = objs.get(oid, {}).get('pos') or [(0.0, 0.0, 0.0)]
        return hit_volumes(self.d, chunks), locators(self.d, chunks), origin[0]

    def encounters(self, site):
        """Encounter ids a 20072 call at `site` can start. The handlers copy a
        u32 table into a local (acc=ptr; memcpy) and index it with native
        114, rand() % n; a constant argument is used as is."""
        _tgt, args = self.calls[site]
        if len(args) >= 2 and self.const(args[1]):
            return [self.const(args[1])]
        i = self.sc.at[site]
        limit = None
        for k in range(i - 1, max(0, i - 40), -1):
            o, op, arg = self.sc.insns[k]
            if op == 0x7d and arg == ('s', NAT_RAND) and limit is None:
                a = self.calls.get(o, (None, []))[1]
                limit = self.const(a[0]) if a else None
            if op in (0x26, 0x27) and self.sc.insns[k - 1][1] == 0x07:
                ptr = self.sc.insns[k - 1][2]
                if ptr[0] not in ('b', 'p') or arg % 4 or not 0 < arg <= 64:
                    return []
                vals = struct.unpack_from('>%dI' % (arg // 4), self.d, ptr[1])
                if limit:
                    vals = vals[:limit]
                return [v for v in dict.fromkeys(vals) if 0 < v < 0x10000]
            if op in (0x7c, 0x00, 0x7f, 0x80):
                break
        return []

    def _local_const(self, i, slot):
        """The constant last stored into local `slot` (acc=&L; push; acc=K;
        store) in the function holding instruction index i."""
        ins, val = self.sc.insns, None
        k = i
        while k > 0 and ins[k][1] not in (0x7f, 0x80):
            k -= 1
        for j in range(k, i - 3):
            if (ins[j][1] in (0x08, 0x09) and ins[j][2] == slot and ins[j + 1][1] == 0x81
                    and ins[j + 2][1] in (0x01, 0x02, 0x03) and ins[j + 3][1] in (0x22, 0x23, 0x24, 0x25)):
                val = ins[j + 2][2]
        return val

    def _indexed_table(self, i, stride):
        """(table, local slot) of the last `table + L[slot] * stride` read
        before instruction index i in its function, or None."""
        ins = self.sc.insns
        for k in range(i - 1, 0, -1):
            o, op, arg = ins[k]
            if op in (0x7f, 0x80):
                return None
            if (op == 0x07 and arg[0] in ('p', 'b') and k + 4 < len(ins)
                    and 0x10 <= ins[k + 2][1] <= 0x1b and ins[k + 4][1:] == (0x01, stride)):
                return arg[1], ins[k + 2][2]
        return None

    def battles(self):
        """Every encounter the area script can start: field enemy touches
        (20072), story battles (20073, or 20019 reading a 36 byte table at a
        constant index) and Mysterious Unison enemies, made by 20050 from a
        32 byte table {u32 encounter, ...} whose row 0 is empty."""
        out = []
        for site, (tgt, args) in sorted(self.calls.items()):
            if tgt == ('s', BATTLE):
                out += self.encounters(site)
            elif tgt == ('s', BOSS) and args and self.const(args[0]):
                out.append(self.const(args[0]))
            elif tgt == ('s', BOSS_TABLE):
                i = self.sc.at[site]
                t = self._indexed_table(i, 36)
                idx = self._local_const(i, t[1]) if t else None
                if idx is not None and t[0] + 36 * idx + 4 <= len(self.d):
                    out.append(struct.unpack_from('>I', self.d, t[0] + 36 * idx)[0])
            elif tgt == ('s', CREATE_ENEMY) and len(args) >= 2 and not (args[1] and args[1][0] == 'b'):
                t = self._indexed_table(self.sc.at[site], 32)
                k = 1
                while t and t[0] + 32 * (k + 1) <= len(self.d):
                    n = struct.unpack_from('>I', self.d, t[0] + 32 * k)[0]
                    if not 0 < n < 0x1000:
                        break
                    out.append(n)
                    k += 1
        return [n for n in dict.fromkeys(out) if 0 < n < 0x10000]

    def loose_gives(self, ents):
        """[{item, flag}] of the constant gives (20081, native 5003) of items
        no entity of `ents` carries. By item: a sparkle's flag is often not
        the one its give sets."""
        held = {e['item'] for e in ents if isinstance(e.get('item'), int)}
        held.update(g['item'] for e in ents for g in e.get('gives', []))
        out = []
        for _site, (tgt, args) in sorted(self.calls.items()):
            if tgt == ('s', GIVE_ITEM) and len(args) >= 3:
                g = (self.const(args[0]), self.const(args[2]) or 0)
            elif tgt == ('n', NAT_ADD_ITEM) and args:
                g = (self.const(args[0]), 0)
            else:
                continue
            if g[0] and g[0] not in held:
                held.add(g[0])
                out.append({'item': g[0], 'flag': g[1]})
        return out

    def summarize(self, start):
        """What a handler at image offset `start` reaches."""
        s = {'warps': [], 'chest': [], 'give': [], 'gold': False, 'shop': [],
             'inn': False, 'talk': [], 'names': [], 'save': False,
             'battle': False, 'session': False, 'encounters': []}
        for site in reach(self.sc, start):
            tgt, args = self.calls.get(site, (None, []))
            if not tgt:
                continue
            kind, sym = tgt
            if kind == 's' and sym in WARPS:
                for k, a in enumerate(args):
                    name = self.string(a)
                    if name and name.lower().endswith('.e'):
                        entry = self.const(args[k + 1]) if k + 1 < len(args) else None
                        s['warps'].append((name[:-2].lower(), entry))
                        break
                else:
                    s['warps'].append((None, None))   # destination computed at run time
            elif kind == 's' and sym == OPEN_CHEST and len(args) >= 4:
                s['chest'].append((self.const(args[0]), self.const(args[1]),
                                   self.text(args[2]), self.const(args[3])))
            elif kind == 's' and sym == GIVE_ITEM and len(args) >= 3:
                s['give'].append((self.const(args[0]), self.text(args[1]), self.const(args[2])))
            elif kind == 's' and sym == GIVE_GOLD:
                s['gold'] = True
            elif kind == 's' and sym == INN:
                s['inn'] = True
            elif kind == 's' and sym == SAVE_HANDLER:
                s['save'] = True
            elif kind == 's' and sym == BATTLE:
                s['battle'] = True
                s['encounters'] += self.encounters(site)
            elif kind == 's' and sym == SESSION:
                s['session'] = True
            elif kind == 'n' and sym == NAT_SHOP and args:
                s['shop'].append(self.const(args[0]))
            elif kind == 's' and sym == TALK and len(args) >= 8:
                name, line = self.text(args[6]), self.text(args[7])
                if name and name not in PARTY:
                    s['names'].append(name)
                if line:
                    s['talk'].append(line)
            elif kind == 's' and sym == BALLOON and len(args) >= 2:
                line = self.text(args[1])
                if line:
                    s['talk'].append(line)
        return s


# --- enemy records (default.xex) -------------------------------------------

class Enemies:
    """Encounter n (1 based) is the 80 byte record n - 1 of the table the
    battle loads from (off_82024100 on the PAL 360): word 0 holds n, then six
    model name pointers (three slots of two alternatives) and the six matching
    name ids as u16 at +28. A name id indexes the enemy name BTX as id - 1.
    The table moves between releases, so both are found by shape."""

    def __init__(self, records, names, slots=None):
        self.records = records        # n -> [(model, name id)]
        self.names = names            # name id -> English name
        self.slots = slots or {}      # n -> [(form 0, form 1)] name ids
        self.by_model = {}
        for n in sorted(records):
            for model, nid in records[n]:
                self.by_model.setdefault(model, nid)

    @classmethod
    def load(cls, xex_path, scripts_dir, btx_mod):
        sys.path.insert(0, str(scripts_dir.parent / "ext" / "KryptonRecomp"))
        try:
            from xex_image import XexImage
            img = XexImage.load(str(xex_path))
        except Exception as exc:  # missing crypto module, bad file
            print(f"enemy names unavailable: {exc!r}", file=sys.stderr)
            return None
        finally:
            sys.path.pop(0)
        return cls.parse(img.data, img.base, btx_mod)

    @classmethod
    def load_elf(cls, path, btx_mod):
        """The PS3 EBOOT.elf: the PT_LOAD segments laid out flat from the
        lowest virtual address, so pointers resolve like on the xex image."""
        elf = Path(path).read_bytes()
        phoff = struct.unpack_from('>Q', elf, 0x20)[0]
        phes, phnum = struct.unpack_from('>HH', elf, 0x36)
        segs = []
        for i in range(phnum):
            kind, _f, off, va, _pa, fsz, _msz, _al = struct.unpack_from('>IIQQQQQQ', elf, phoff + i * phes)
            if kind == 1 and fsz:
                segs.append((va, off, fsz))
        base = min(s[0] for s in segs)
        d = bytearray(max(va + fsz for va, _o, fsz in segs) - base)
        for va, off, fsz in segs:
            d[va - base:va - base + fsz] = elf[off:off + fsz]
        return cls.parse(bytes(d), base, btx_mod)

    @staticmethod
    def find_table(d, base):
        """Offset in d of the 80 byte record table, found by shape, or None."""
        for o in range(0, len(d) - 80 * 32, 4):
            if d[o:o + 2] == b'\0\1' and all(
                    struct.unpack_from('>H', d, o + 80 * k)[0] == k + 1 and
                    0 <= struct.unpack_from('>I', d, o + 80 * k + 4)[0] - base < len(d)
                    for k in range(32)):
                return o
        return None

    @classmethod
    def parse(cls, d, base, btx_mod):
        def string(addr):
            o = addr - base
            if not 0 <= o < len(d):
                return None
            end = d.find(b'\0', o, o + 64)
            return d[o:end].decode('latin1') if end >= 0 else None

        table = cls.find_table(d, base)
        if table is None:
            print("enemy names unavailable: no enemy table in default.xex", file=sys.stderr)
            return None
        records, slots, n = {}, {}, 1
        while table + 80 * n <= len(d) and struct.unpack_from('>H', d, table + 80 * (n - 1))[0] == n:
            r = table + 80 * (n - 1)
            models = [string(v) for v in struct.unpack_from('>6I', d, r + 4)]
            ids = struct.unpack_from('>6H', d, r + 28)
            records[n] = [(m, i) for m, i in zip(models, ids) if m and i]
            slots[n] = [(ids[2 * s], ids[2 * s + 1]) for s in range(3) if ids[2 * s]]
            n += 1
        used = {i for slots in records.values() for _m, i in slots}

        # The name block is the smallest BTX that names every id in use; the
        # skill and comment blocks are as large but hold placeholders.
        best = None
        for _off, langs in btx_mod.find_btx(d):
            usa = langs.get('USA ', {})
            if all(i - 1 in usa and b'_UnitedStates' not in usa[i - 1] for i in used):
                if best is None or len(usa) < len(best['USA ']):
                    best = langs
        names = {}

        def text(raw, lang):
            return clean(re.sub(r'<#(\d+)>', lambda mm: chr(int(mm.group(1))),
                                l10n.decode(btx_mod, raw, lang)))

        for i in used:
            raw = (best or {}).get('USA ', {}).get(i - 1)
            if raw is not None:
                tr = {c: text(best[lang][i - 1], lang) for c, lang in l10n.LANG.items()
                      if best.get(lang, {}).get(i - 1)}
                names[i] = l10n.L(text(raw, 'USA '), tr)
        return cls(records, names, slots)

    def encounter_names(self, n):
        """One name per enemy; one that changes form in light or shadow is
        `first → second`."""
        out = []
        for a, b in self.slots.get(n, []):
            first, second = self.names.get(a), self.names.get(b)
            if first and second and str(first) != str(second):
                out.append(l10n.changed(first, second))
            elif first or second:
                out.append(first or second)
        return list(dict.fromkeys(out))


def centre(points):
    n = len(points)
    return tuple(round(sum(p[k] for p in points) / n, 3) for k in range(3))


def entity(kind, pos, label, origin=(0.0, 0.0, 0.0), **extra):
    detail = extra.get('detail')
    e = {'kind': kind, 'x': round(pos[0] + origin[0], 3), 'y': round(pos[1] + origin[1], 3),
         'z': round(pos[2] + origin[2], 3), 'label': str(label)}
    e.update({k: v for k, v in extra.items() if v is not None and v != ''})
    if detail:
        e['detail'] = str(detail)
    tr = l10n.tr_of(label, detail)
    if tr:
        e['tr'] = tr
    return e


def gives_of(gives):
    """[{item, flag}] of the constant item gives (20081); flag 0 is a repeatable give."""
    out = []
    for item, _text, flag in gives:
        g = {'item': item, 'flag': flag if isinstance(flag, int) else 0}
        if isinstance(item, int) and item > 0 and g not in out:
            out.append(g)
    return out


def analyse(area, names, enemies=None):
    """Entities of one area, plus a list of things found without a position."""
    objs = area.objects()
    hits, locs, origin = area.map_model(objs)
    records = area.records()
    out, unplaced = [], []

    def hit_pos(num):
        pts = hits.get(num)
        return centre(pts) if pts else None

    def handlers(rec):
        fns = [rec['fn']] + rec['args']
        return [f[1] for f in fns if f and f[0] == 'p' and f[1] > 0x18]

    # Chests: created with an opened flag, opened through lib export 151.
    chest_items = {}
    for rec in records:
        if rec['fn'] == ('s', CHEST_HANDLER):
            for h in handlers(rec):
                for obj, item, name, flag in area.summarize(h)['chest']:
                    chest_items[(obj or rec['hi'], flag)] = (item, name)
    for oid, o in sorted(objs.items()):
        if o['creator'] != CREATE_CHEST:
            continue
        item = next((v for (ob, fl), v in chest_items.items() if ob == oid or (fl and fl == o['flag'])), None)
        label = l10n.fmt('chest_named', item[1]) if item and item[1] else 'Chest'
        detail = 'item %d' % item[0] if item and item[0] else None
        for p in o['pos'] or []:
            out.append(entity('chest', p, label, detail=detail, flag=o['flag'],
                              item=item[0] if item else None))
        if not o['pos']:
            unplaced.append('chest obj %d' % oid)

    # Sparkles: "standing in hit 0x90nn" records whose last argument is a flag;
    # the item is the one given under the same flag.
    gives = {}
    for site, (tgt, args) in area.calls.items():
        if tgt == ('s', GIVE_ITEM) and len(args) >= 3:
            flag = area.const(args[2])
            if flag:
                gives.setdefault(flag, (area.const(args[0]), area.text(args[1])))
        elif tgt == ('s', GIVE_GOLD) and len(args) >= 2:
            flag, gold = area.const(args[1]), area.const(args[0])
            if flag and gold:
                gives.setdefault(flag, (None, '%d G' % gold))
    sparkle_hits, unnamed = set(), {}
    for rec in records:
        if rec['fn'] and rec['fn'][0] == 's' and rec['fn'][1] in SPARKLES and 0x9000 < rec['lo'] <= 0x90ff:
            flag = area.const(rec['args'][3])
            if not flag:
                continue
            num = rec['lo'] & 0xff
            sparkle_hits.add(num)
            item = gives.get(flag)
            p = hit_pos(num)
            label = l10n.fmt('hidden_named', item[1]) if item and item[1] else 'Hidden item'
            if p:
                out.append(entity('chest', p, label, origin, flag=flag,
                                  item=item[0] if item else None, detail='sparkle'))
                if not item:
                    unnamed[num] = len(out) - 1
            else:
                unplaced.append('sparkle hit %d' % num)

    # Save points: record handler 169, args (obj, -1, save location).
    saves = set()
    for rec in records:
        if rec['fn'] == ('s', SAVE_HANDLER):
            oid = area.const(rec['args'][0])
            saves.add(oid)
    for oid, o in objs.items():
        if (o['model'] or '').startswith('etc03_'):
            saves.add(oid)
    for oid in sorted(s for s in saves if s is not None):
        for p in objs.get(oid, {}).get('pos', []):
            out.append(entity('save', p, 'Save point'))

    # Records keyed on an object (talk) or on a hit volume (walk in, examine).
    talkers, hit_info = {}, {}
    for rec in records:
        fn = rec['fn']
        if fn and fn[0] == 's' and fn[1] in {CHEST_HANDLER, SAVE_HANDLER, SAVE_NEAR} | SPARKLES:
            continue
        hit = None
        if 0x9000 < rec['lo'] <= 0x90ff:
            hit = rec['lo'] & 0xff
        elif fn and fn[0] == 's' and fn[1] in EXAMINES:
            v = area.const(rec['args'][0])
            if v and 0x9000 < v <= 0x90ff:
                hit = v & 0xff
        elif fn == ('s', EXAMINE_HIT):
            v = area.const(rec['args'][1])
            if v and 0x9000 < v <= 0x90ff:
                hit = v & 0xff
        summ = None
        for h in handlers(rec):
            s = area.summarize(h)
            if summ is None:
                summ = s
            else:
                for k, v in s.items():
                    summ[k] = summ[k] + v if isinstance(v, list) else (summ[k] or v)
        if summ is None:
            continue
        if hit is not None:
            info = hit_info.setdefault(hit, {'warps': [], 'talk': [], 'give': [], 'walk': False})
            info['warps'] += summ['warps']
            info['talk'] += summ['talk']
            info['give'] += summ['give']
            info['walk'] |= rec['type'] == 7
        elif rec['flags'] & 1 and rec['hi'] not in (0, 1, 0xffff) and rec['type'] in (6, 13):
            t = talkers.setdefault(rec['hi'], summ)
            if t is not summ:
                for k, v in summ.items():
                    t[k] = t[k] + v if isinstance(v, list) else (t[k] or v)

    for oid, s in sorted(talkers.items()):
        o = objs.get(oid)
        if not o or o['creator'] in (CREATE_CHEST, CREATE_ENEMY) or s['battle']:
            continue
        name = party_name(o['model']) or (s['names'][0] if s['names'] else None)
        if s['session']:
            kind, label = 'npc', l10n.fmt('session_named', name) if name else 'Score piece session'
        elif s['shop']:
            kind = 'shop'
            label = (l10n.fmt('shopinn_named' if s['inn'] else 'shop_named', name) if name
                     else 'Shop and inn' if s['inn'] else 'Shop')
        elif s['inn']:
            kind, label = 'shop', l10n.fmt('inn_named', name) if name else 'Inn'
        else:
            kind, label = 'npc', name or 'NPC'
        # Names only: dialogue is story text.
        detail = None
        shops = list(dict.fromkeys(x for x in s['shop'] if x is not None))
        if len(shops) > 1:
            detail = l10n.fmt('shop_ids', ', '.join(map(str, shops)))
        gifts = [g[1] for g in s['give'] if g[1]]
        if gifts:
            gift = l10n.fmt('session_rewards' if s['session'] else 'gives', l10n.join(dict.fromkeys(gifts)))
            detail = l10n.cat(gift, detail)
        if not o['pos']:
            unplaced.append('npc obj %d' % oid)
        for p in o['pos']:
            out.append(entity(kind, p, label, detail=detail, object_id=oid,
                              shop=s['shop'][0] if s['shop'] else None,
                              shops=shops or None, gives=gives_of(s['give']) or None))

    # A sparkle whose flag no give shares: the item its spot's examine gives.
    for num, k in unnamed.items():
        item = next((g for g in hit_info.get(num, {}).get('give', []) if isinstance(g[0], int) and g[0] > 0), None)
        if item:
            out[k] = entity('chest', (out[k]['x'], out[k]['y'], out[k]['z']),
                            l10n.fmt('hidden_named', item[1]) if item[1] else 'Hidden item',
                            flag=out[k]['flag'], item=item[0], detail='sparkle')

    for num, info in sorted(hit_info.items()):
        p = hit_pos(num)
        if info['warps']:
            dests = list(dict.fromkeys(w[0] for w in info['warps']))
            if len(dests) > 1 and None in dests:
                dests.remove(None)
            for dest in dests:
                entry = next((w[1] for w in info['warps'] if w[0] == dest), None)
                label = l10n.fmt('to_area', names.get(dest) or dest) if dest else 'Exit'
                extra = {'entry': entry & 0xff} if entry and entry & 0xf000 == 0xa000 else {}
                if p:
                    out.append(entity('passage', p, label, origin, dest=dest, **extra))
                else:
                    unplaced.append('passage hit %d -> %s' % (num, dest))
        elif num not in sparkle_hits and (info['talk'] or info['give']) and not info['walk']:
            label = info['talk'][0] if info['talk'] else 'Examine'
            if p:
                out.append(entity('interact', p, l10n.shorten(label, lambda t: clean(t, 48)), origin,
                                  detail=info['talk'][0] if info['talk'] else None,
                                  gives=gives_of(info['give']) or None))
            else:
                unplaced.append('examine hit %d' % num)

    # Field enemies: made by export 20050 and placed by export 15 (once per
    # chapter setup); their touch record's handler starts the battle.
    groups = {}
    for rec in records:
        if rec['type'] == 13 and rec['flags'] & 1:
            for h in handlers(rec):
                groups.setdefault(rec['hi'], []).extend(area.summarize(h)['encounters'])
    for oid, o in sorted(objs.items()):
        if o['creator'] != CREATE_ENEMY:
            continue
        encs = list(dict.fromkeys(groups.get(oid, [])))
        model_type = enemies.by_model.get(o['model']) if enemies else None
        found = []
        for n in encs:
            found += enemies.encounter_names(n) if enemies else []
        found = list(dict.fromkeys(found))
        if not found and model_type and enemies.names.get(model_type):
            found = [enemies.names[model_type]]
        label = l10n.join(found) if found else 'Enemy'
        detail = None
        if encs:
            detail = l10n.fmt('encounter' if len(encs) == 1 else 'encounters', ', '.join(map(str, encs)))
        if not o['pos']:
            unplaced.append('enemy obj %d' % oid)
        for p in o['pos']:
            out.append(entity('enemy', p, label, detail=detail, object_id=oid,
                              enemy_type=model_type, encounters=encs or None))

    # Same marker twice (an object placed by several chapter setups at one spot).
    uniq = []
    for e in out:
        if not any(u['kind'] == e['kind'] and u['label'] == e['label'] and
                   u.get('detail') == e.get('detail') and
                   abs(u['x'] - e['x']) + abs(u['z'] - e['z']) < 0.75 for u in uniq):
            uniq.append(e)
    return uniq, unplaced, locs


# --- inputs ----------------------------------------------------------------

def load_module(scripts_dir, name):
    path = scripts_dir / f"{name}.py"
    if not path.is_file():
        fail(f"{path} not found; pass --scripts-dir (EternalSonataReprise/scripts)")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def release_roots(game_dir, release):
    return (game_dir, game_dir / f"{release}-pal", game_dir / f"{release}-usa")


def detect_release(game_dir):
    for cand in (game_dir, *release_roots(game_dir, "ps3")):
        if (cand / "index.vmtoc").is_file() and (
                cand.name.lower().startswith("ps3") or (cand / "ps3-converted.txt").is_file()):
            return "ps3"
    return "360"


def find_data_root(game_dir, release="360"):
    for cand in release_roots(game_dir, release):
        if (cand / "index.vmtoc").is_file():
            return cand
    fail(f"no index.vmtoc in {game_dir}; pass --game-dir pointing at the {release} data")


def area_names(scripts_dir):
    names = {}
    path = scripts_dir.parent / "docs" / "cfdata_names.txt"
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            parts = line.split("\t", 1)
            if len(parts) == 2 and parts[1].strip():
                names[parts[0].strip().lower()] = parts[1].strip()
    return names


def decoded_tree(args, unpack_e, release):
    """A folder holding cfdata/*.e decoded, and whether it is temporary."""
    if args.extracted:
        if not (args.extracted / "cfdata").is_dir():
            fail(f"{args.extracted} has no cfdata folder")
        return args.extracted, False
    data_root = find_data_root(args.game_dir.resolve(), release)
    exe = args.scripts_dir / "unpack_e.exe"
    if exe.is_file() and os.name == "nt":
        tmp = Path(tempfile.mkdtemp(prefix="es_entities_"))
        atexit.register(shutil.rmtree, tmp, ignore_errors=True)   # a failed run must not leave 4 GB
        print(f"decoding with {exe.name} into {tmp} (about 4 GB, removed afterwards) ...")
        subprocess.run([str(exe), str(data_root), str(tmp)], check=True,
                       stdout=subprocess.DEVNULL)
        return tmp, True
    return data_root, None   # decode per file in Python


def read_area(tree, mode, unpack_e, toc, name):
    if mode is None:
        data, _, _ = unpack_e.unpack_file(f"cfdata/{name}", str(tree), toc)
        return data
    path = tree / "cfdata" / name
    if not path.is_file():
        alt = [p for p in (tree / "cfdata").iterdir() if p.name.lower() == name.lower()]
        if not alt:
            return None
        path = alt[0]
    return path.read_bytes()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "assets")
    ap.add_argument("--scripts-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "scripts")
    ap.add_argument("--extracted", type=Path, help="already decoded .e tree (holds cfdata/)")
    ap.add_argument("--release", choices=("360", "ps3"), help="default: detected from --game-dir")
    ap.add_argument("--eboot", type=Path,
                    default=ROOT.parent / "EternalSonataReprise-Assets" / "EBOOT.elf",
                    help="decrypted PS3 EBOOT.elf, for enemy names (ps3 only)")
    ap.add_argument("--out", type=Path, help="default: pack/maps/<release>/entities.json")
    ap.add_argument("--lang", default="USA", help="text language (USA, GBR, FRA, ITA, DEU, ESP)")
    ap.add_argument("--areas", nargs="*", help="only these area ids")
    ap.add_argument("--report", action="store_true", help="print per-area counts")
    args = ap.parse_args()
    args.scripts_dir = args.scripts_dir.resolve()
    release = args.release or detect_release(args.game_dir.resolve())
    if args.out is None:
        args.out = ROOT / "pack" / "maps" / release / "entities.json"

    unpack_e = load_module(args.scripts_dir, "unpack_e")
    btx = load_module(args.scripts_dir, "btx")
    names = area_names(args.scripts_dir)
    lang = args.lang.upper().ljust(4)[:4]

    enemies, xex = None, None
    if release == "ps3":
        if args.eboot.is_file():
            enemies = Enemies.load_elf(args.eboot, btx)
        else:
            print(f"enemy names unavailable: {args.eboot} not found (--eboot)", file=sys.stderr)
    else:
        for cand in release_roots(args.game_dir, release):
            if (cand / "default.xex").is_file() and (cand / "index.vmtoc").is_file():
                xex = cand / "default.xex"
                break
        if xex:
            enemies = Enemies.load(xex, args.scripts_dir, btx)
        else:
            print("enemy names unavailable: no default.xex next to the game data", file=sys.stderr)

    tree, temporary = decoded_tree(args, unpack_e, release)
    toc = None
    if temporary is None:
        print("decoding in Python; this takes a long time (pass --extracted to skip)")
        toc = unpack_e.load_toc(str(tree))
        files = sorted(k.split("/", 1)[1] for k in toc if k.startswith("cfdata/"))
    else:
        files = sorted(p.name.lower() for p in (tree / "cfdata").iterdir())
    areas = [m.group(1) for m in map(AREA_RE.match, files) if m]
    if args.areas:
        areas = [a for a in areas if a in set(x.lower() for x in args.areas)]

    titles = l10n.Titles(names, lambda f: read_area(tree, temporary, unpack_e, toc, f), btx)

    result, report, events = {}, {}, {}
    try:
        for area_id in areas:
            data = read_area(tree, temporary, unpack_e, toc, f"{area_id}.e")
            if data is None:
                continue
            try:
                area = Area(area_id, data, btx, lang, release == 'ps3')
                ents, unplaced, _locs = analyse(area, titles, enemies)
            except Exception as exc:  # one bad area must not stop the rest
                print(f"{area_id}: {exc!r}", file=sys.stderr)
                continue
            result[area_id] = ents
            report[area_id] = unplaced
            ev = {'battles': area.battles(), 'gives': area.loose_gives(ents)}
            if ev['battles'] or ev['gives']:
                events[area_id] = {k: v for k, v in ev.items() if v}
    finally:
        if temporary:
            shutil.rmtree(tree, ignore_errors=True)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (args.out.parent / "events.json").write_text(json.dumps(events, indent=1) + "\n", encoding="utf-8")

    totals = {}
    for ents in result.values():
        for e in ents:
            totals[e['kind']] = totals.get(e['kind'], 0) + 1
    if args.report:
        for area_id, ents in result.items():
            kinds = {}
            for e in ents:
                kinds[e['kind']] = kinds.get(e['kind'], 0) + 1
            miss = report.get(area_id)
            print(f"{area_id:6} {kinds}" + (f"  unplaced: {miss}" if miss else ""))
    empty = [a for a, e in result.items() if not e]
    print(f"wrote {args.out} ({release}): {len(result)} areas, {totals}, {len(empty)} empty")


if __name__ == "__main__":
    main()
