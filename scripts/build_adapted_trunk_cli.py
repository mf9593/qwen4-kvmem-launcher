# -*- coding: utf-8 -*-
"""Merge OpenCode LoRA adapter into a Qwen4-35B-A3B GGUF (dequant -> +delta -> requantize
only the adapted attention tensors; all other tensors are copied byte-identically).

Works on BOTH:
  - Strata prepared trunk (trunk40-*.gguf) for Strata q4-lite (recommended: --dtype q8_0
    keeps expert slots at 5838; BF16 output wastes VRAM and drops slots).
  - Standard GGUF shard 1 (e.g. *GSQ-RCO-IQ3_XXS*-00001-of-00002.gguf) for llama.cpp /
    PolyStrata (contains blk.3..39 attention matrices + MTP; shard 2 PLE stays untouched).

Usage:
  pip install gguf numpy
  python build_adapted_trunk_cli.py SRC.gguf ADP_LORA.gguf OUT.gguf [--alpha 64] [--rank 32] [--dtype q8_0]
"""
import gguf, numpy as np, os, struct, time, sys, argparse, hashlib
from gguf import quants
from gguf.gguf_reader import GGUFReader

ALIGN = 32


def align(x, a=ALIGN):
    return (x + a - 1) // a * a


def parse_kv_end(path):
    f = open(path, 'rb')
    magic, ver, nt, nk = struct.unpack('<4sIQQ', f.read(24))
    assert magic == b'GGUF'
    sizes = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}

    def rd_str():
        n = struct.unpack('<Q', f.read(8))[0]
        return f.read(n)

    def skip_val(t):
        if t == 8:
            n = struct.unpack('<Q', f.read(8))[0]
            f.seek(n, 1)
        elif t == 9:
            et, cnt = struct.unpack('<IQ', f.read(12))
            if et in sizes:
                f.seek(cnt * sizes[et], 1)
            elif et == 8:
                for _ in range(cnt):
                    n = struct.unpack('<Q', f.read(8))[0]
                    f.seek(n, 1)
            else:
                raise ValueError('nested arr %d' % et)
        elif t in sizes:
            f.seek(sizes[t], 1)
        else:
            raise ValueError('kv type %d' % t)

    for _ in range(nk):
        rd_str()
        t = struct.unpack('<I', f.read(4))[0]
        skip_val(t)
    pos = f.tell()
    f.close()
    return pos, (magic, ver, nt, nk)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('adp')
    ap.add_argument('out')
    ap.add_argument('--alpha', type=float, default=64.0)
    ap.add_argument('--rank', type=float, default=32.0)
    ap.add_argument('--dtype', choices=['bf16', 'q8_0'], default='q8_0')
    a = ap.parse_args()
    out_type = gguf.GGMLQuantizationType.BF16 if a.dtype == 'bf16' else gguf.GGMLQuantizationType.Q8_0
    SRC, ADP, OUT = a.src, a.adp, a.out
    if os.path.exists(OUT):
        raise SystemExit('refusing to overwrite existing OUT: ' + OUT)
    t0 = time.time()
    kv_end, hdr = parse_kv_end(SRC)
    print('kv_end', kv_end, hdr, flush=True)
    ad = GGUFReader(ADP, 'r')
    at = {t.name: t for t in ad.tensors}
    scale = a.alpha / a.rank
    bases = sorted(n[:-7] for n in at if n.endswith('.lora_a'))
    rd = GGUFReader(SRC, 'r')
    tf = {t.name: t for t in rd.tensors}
    missing = [b for b in bases if b not in tf]
    if missing:
        raise SystemExit('adapter bases missing in trunk: %r' % missing)
    print('adapted bases', len(bases), flush=True)
    newbytes = {}
    for b in bases:
        bt = tf[b]
        la = at[b + '.lora_a'].data.astype(np.float32)
        lb = at[b + '.lora_b'].data.astype(np.float32)
        base = quants.dequantize(bt.data, bt.tensor_type)
        delta = (lb @ la) * scale
        assert delta.shape == base.shape, (b, delta.shape, base.shape)
        merged = base + delta
        q = quants.quantize(merged, out_type)
        raw = np.ascontiguousarray(q).tobytes()
        n = int(np.prod([int(x) for x in bt.shape]))
        exp = n * 2 if a.dtype == 'bf16' else (n // 32) * 34
        assert len(raw) == exp, (b, len(raw), exp)
        newbytes[b] = raw
    print('adapted tensors prepared', len(newbytes), 'in %.1fs' % (time.time() - t0), flush=True)

    tensors = rd.tensors
    info_size = 0
    for t in tensors:
        info_size += 8 + len(t.name.encode()) + 4 + 8 * len(t.shape) + 4 + 8
    data_base = align(kv_end + info_size)
    off = 0
    layout = []
    for t in tensors:
        name = t.name
        shape = [int(x) for x in t.shape]
        nb = len(newbytes[name]) if name in newbytes else t.n_bytes
        typ = out_type if name in newbytes else t.tensor_type
        off = align(off)
        layout.append((name, shape, typ, off, nb, name in newbytes))
        off += nb
    total = data_base + off
    print('new file size', total, 'data_base', data_base, 'growth', total - os.path.getsize(SRC), flush=True)

    with open(SRC, 'rb') as fi, open(OUT, 'wb') as fo:
        fi.seek(0)
        fo.write(fi.read(kv_end))
        for name, shape, typ, o, nb, mod in layout:
            eb = name.encode()
            fo.write(struct.pack('<Q', len(eb)))
            fo.write(eb)
            fo.write(struct.pack('<I', len(shape)))
            fo.write(struct.pack('<%dQ' % len(shape), *shape))
            fo.write(struct.pack('<I', int(typ)))
            fo.write(struct.pack('<Q', o))
        cur = fo.tell()
        if cur < data_base:
            fo.write(b'\0' * (data_base - cur))
        for i, (name, shape, typ, o, nb, mod) in enumerate(layout):
            cur = fo.tell()
            want = data_base + o
            if cur < want:
                fo.write(b'\0' * (want - cur))
            if mod:
                fo.write(newbytes[name])
            else:
                t = tensors[i]
                fi.seek(t.data_offset)
                left = t.n_bytes
                while left > 0:
                    chunk = fi.read(min(32 * 1024 * 1024, left))
                    if not chunk:
                        raise IOError('eof copying ' + name)
                    fo.write(chunk)
                    left -= len(chunk)
            if (i + 1) % 200 == 0:
                print('written', i + 1, '/', len(layout), '%.0fs' % (time.time() - t0), flush=True)
        fo.flush()
        fo.truncate(data_base + off)
    # Post-write structural sanity check (metadata-only read) + SHA-256
    rd_out = GGUFReader(OUT, 'r')
    assert len(rd_out.tensors) == len(tensors), 'tensor count changed'
    for t in rd_out.tensors:
        if t.name in newbytes:
            assert t.tensor_type == out_type and t.n_bytes == len(newbytes[t.name]), 'bad merged tensor: ' + t.name
    h = hashlib.sha256()
    with open(OUT, 'rb') as f:
        for blk in iter(lambda: f.read(32 * 1024 * 1024), b''):
            h.update(blk)
    print('verified OK; written', OUT, os.path.getsize(OUT), 'in %.0fs' % (time.time() - t0), flush=True)
    print('OUT sha256:', h.hexdigest(), flush=True)


if __name__ == '__main__':
    main()
