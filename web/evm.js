/* A small Ethereum Virtual Machine (EVM), the same as network/evm.py.
   The website uses it to run the Solidity contract while it checks a chain. */
const EVM = (() => {
  const M = 1n << 256n, U64 = (1n << 64n) - 1n, MAX_STEPS = 200000, MAX_MEMORY = 100000;
  const toHex = b => Array.from(b, x => x.toString(16).padStart(2, '0')).join('');
  const fromHex = h => Uint8Array.from(h.match(/../g) || [], x => parseInt(x, 16));
  const num = b => b.length ? BigInt('0x' + toHex(b)) : 0n;
  const word = n => fromHex(n.toString(16).padStart(64, '0'));
  const join = (...parts) => { const o = []; for (const p of parts) for (const x of p) o.push(x); return Uint8Array.from(o); };
  const refuse = m => { throw Error('smart contract refused: ' + m); };

  /* ---- Keccak-256, the hash function of Ethereum ---- */
  const RC = []; { let r = 1; for (let i = 0; i < 24; i++) { let c = 0n; for (let j = 0; j < 7; j++) { if (r & 1) c |= 1n << BigInt((1 << j) - 1); r = (r << 1) ^ (r & 0x80 ? 0x171 : 0); } RC.push(c); } }
  const rot = (x, n) => { n = BigInt(n % 64); return (x << n | x >> 64n - n) & U64; };
  function keccak(input) {
    const d = new Uint8Array((Math.floor(input.length / 136) + 1) * 136); d.set(input);
    d[input.length] ^= 1; d[d.length - 1] ^= 0x80;
    let a = Array(25).fill(0n);
    for (let s = 0; s < d.length; s += 136) {
      for (let i = 0; i < 17; i++) a[i] ^= num(d.slice(s + 8 * i, s + 8 * i + 8).reverse());
      for (const rc of RC) {
        const c = [0, 1, 2, 3, 4].map(x => a[x] ^ a[x + 5] ^ a[x + 10] ^ a[x + 15] ^ a[x + 20]);
        a = a.map((v, i) => v ^ c[(i + 4) % 5] ^ rot(c[(i + 1) % 5], 1));
        let x = 1, y = 0, lane = a[1];
        for (let t = 0; t < 24; t++) {
          [x, y] = [y, (2 * x + 3 * y) % 5];
          const next = a[x + 5 * y]; a[x + 5 * y] = rot(lane, (t + 1) * (t + 2) / 2); lane = next;
        }
        for (let q = 0; q < 25; q += 5) { const row = a.slice(q, q + 5); for (let k = 0; k < 5; k++) a[q + k] = row[k] ^ (~row[(k + 1) % 5] & U64 & row[(k + 2) % 5]); }
        a[0] ^= rc;
      }
    }
    return join(...a.slice(0, 4).map(v => fromHex(v.toString(16).padStart(16, '0')).reverse()));
  }

  /* ---- the machine ---- */
  const sg = x => BigInt.asIntN(256, x), bit = b => b ? 1n : 0n;
  const pow = (b, e) => { let r = 1n; for (; e; e >>= 1n) { if (e & 1n) r = r * b % M; b = b * b % M; } return r; };
  const TWO = {
    0x01: (a, b) => a + b, 0x02: (a, b) => a * b, 0x03: (a, b) => a - b, 0x04: (a, b) => b ? a / b : 0n, 0x05: (a, b) => b ? sg(a) / sg(b) : 0n,
    0x06: (a, b) => b ? a % b : 0n, 0x07: (a, b) => b ? sg(a) % sg(b) : 0n, 0x0a: pow,
    0x10: (a, b) => bit(a < b), 0x11: (a, b) => bit(a > b), 0x12: (a, b) => bit(sg(a) < sg(b)), 0x13: (a, b) => bit(sg(a) > sg(b)),
    0x14: (a, b) => bit(a === b), 0x16: (a, b) => a & b, 0x17: (a, b) => a | b, 0x18: (a, b) => a ^ b,
    0x1a: (a, b) => a < 32n ? b >> 8n * (31n - a) & 255n : 0n, 0x1b: (a, b) => a < 256n ? b << a : 0n, 0x1c: (a, b) => a < 256n ? b >> a : 0n,
    0x1d: (a, b) => sg(b) >> (a < 256n ? a : 255n)
  };
  function execute(code, storage, caller, data) {   // -> {ok, out, store}; if ok is false, nothing changes
    const stack = [], store = new Map(storage), jumps = new Set();
    let mem = new Uint8Array(0), pc = 0;
    const fail = out => ({ ok: false, out: out || new Uint8Array(0), store: storage });
    for (let i = 0; i < code.length; i += code[i] >= 0x60 && code[i] <= 0x7f ? code[i] - 0x5e : 1) if (code[i] === 0x5b) jumps.add(i);
    const EMPTY = {};
    const pop = () => { if (!stack.length) throw EMPTY; return stack.pop(); };
    const tooBig = () => refuse('the contract uses too much memory');
    const grow = (at, size) => {
      if (!size) return;
      if (at + size > BigInt(MAX_MEMORY)) tooBig();
      const end = Number(at + size); if (end > mem.length) { const m = new Uint8Array(Math.ceil(end / 32) * 32); m.set(mem); mem = m; }
    };
    const load = (at, size) => { grow(at, size); return size ? mem.slice(Number(at), Number(at + size)) : new Uint8Array(0); };
    const save = (at, v) => { grow(at, BigInt(v.length)); if (v.length) mem.set(v, Number(at)); };
    const part = (src, at, size) => { if (size > BigInt(MAX_MEMORY)) tooBig(); const o = new Uint8Array(Number(size)); if (at < BigInt(src.length)) o.set(src.slice(Number(at), Number(at + size))); return o; };
    try {
      for (let step = 0; step < MAX_STEPS; step++) {
        const op = pc < code.length ? code[pc] : 0; pc++;
        if (op >= 0x5f && op <= 0x7f) { const n = op - 0x5f; stack.push(num(part(code, BigInt(pc), BigInt(n)))); pc += n; }
        else if (op >= 0x80 && op <= 0x8f) { const n = op - 0x7f; if (stack.length < n) throw EMPTY; stack.push(stack[stack.length - n]); }
        else if (op >= 0x90 && op <= 0x9f) { const n = op - 0x8e, l = stack.length; if (l < n) throw EMPTY;[stack[l - 1], stack[l - n]] = [stack[l - n], stack[l - 1]]; }
        else if (TWO[op]) { const a = pop(), b = pop(); stack.push(BigInt.asUintN(256, TWO[op](a, b))); }
        else if (op === 0x00) return { ok: true, out: new Uint8Array(0), store };
        else if (op === 0x08 || op === 0x09) { const a = pop(), b = pop(), n = pop(); stack.push(n ? (op === 8 ? a + b : a * b) % n : 0n); }
        else if (op === 0x0b) { const k = pop(), x = pop(); stack.push(k < 31n ? BigInt.asUintN(256, BigInt.asIntN(Number(8n * k + 8n), x)) : x); }
        else if (op === 0x15) stack.push(bit(pop() === 0n));
        else if (op === 0x19) stack.push(M - 1n - pop());
        else if (op === 0x20) { const at = pop(), size = pop(); stack.push(num(keccak(load(at, size)))); }
        else if (op === 0x33) stack.push(caller);                           // msg.sender
        else if (op === 0x34) stack.push(0n);                               // no ether here
        else if (op === 0x35) stack.push(num(part(data, pop(), 32n)));
        else if (op === 0x36) stack.push(BigInt(data.length));
        else if (op === 0x38) stack.push(BigInt(code.length));
        else if (op === 0x37 || op === 0x39) { const to = pop(), at = pop(), size = pop(); save(to, part(op === 0x37 ? data : code, at, size)); }
        else if (op === 0x50) pop();
        else if (op === 0x51) stack.push(num(load(pop(), 32n)));
        else if (op === 0x52) { const at = pop(), v = pop(); save(at, word(v)); }
        else if (op === 0x53) { const at = pop(), v = pop(); save(at, Uint8Array.of(Number(v & 255n))); }
        else if (op === 0x54) stack.push(store.get(pop()) || 0n);           // read the blockchain storage
        else if (op === 0x55) { const k = pop(), v = pop(); store.set(k, v); }  // write the blockchain storage
        else if (op === 0x56 || op === 0x57) { const to = pop(); if (op === 0x56 || pop()) { if (to >= BigInt(code.length) || !jumps.has(Number(to))) return fail(); pc = Number(to); } }
        else if (op === 0x58) stack.push(BigInt(pc - 1));
        else if (op === 0x59) stack.push(BigInt(mem.length));
        else if (op === 0x5b) { /* JUMPDEST */ }
        else if (op >= 0xa0 && op <= 0xa4) { const at = pop(), size = pop(); load(at, size); for (let i = 0xa0; i < op; i++) pop(); }
        else if (op === 0xf3 || op === 0xfd) { const at = pop(), size = pop(), out = load(at, size); return op === 0xf3 ? { ok: true, out, store } : fail(out); }
        else return fail();
        if (stack.length > 1024) return fail();
      }
    } catch (e) { if (e === EMPTY) return fail(); throw e; }
    refuse('the contract runs too long');
  }

  /* ---- calling Solidity functions (ABI) ---- */
  const utf8 = new TextEncoder();
  function encode(signature, args) {
    if (typeof signature !== 'string' || !signature.endsWith(')') || !signature.includes('(')) refuse('wrong function');
    const inner = signature.slice(signature.indexOf('(') + 1, -1), types = inner ? inner.split(',') : [];
    if (!Array.isArray(args) || args.length !== types.length) refuse('wrong number of arguments');
    let head = [], tail = [];
    types.forEach((kind, i) => {
      const v = args[i];
      if (typeof v !== 'string' || [...v].length > 500) refuse('wrong argument');
      if (kind === 'address') { if (!/^0x[0-9a-f]{40}$/.test(v)) refuse('wrong address'); head.push(...word(BigInt(v))); }
      else if (kind === 'string') {
        const raw = utf8.encode(v); head.push(...word(BigInt(32 * types.length + tail.length)));
        tail.push(...word(BigInt(raw.length)), ...raw, ...new Uint8Array((32 - raw.length % 32) % 32));
      } else refuse('wrong argument type');
    });
    return join(keccak(utf8.encode(signature)).slice(0, 4), head, tail);
  }
  const text = out => new TextDecoder().decode(out.slice(64, 64 + Number(num(out.slice(32, 64)))));
  const address = out => '0x' + toHex(out.slice(12, 32));
  const reason = out => toHex(out.slice(0, 4)) === '08c379a0' ? text(out.slice(4)) : 'the contract stopped with an error';
  function deploy(bytecode, sender) {
    if (typeof bytecode !== 'string' || bytecode.length > 50000 || !/^0x([0-9a-f]{2})*$/.test(bytecode)) refuse('wrong bytecode');
    const r = execute(fromHex(bytecode.slice(2)), new Map(), BigInt(sender), new Uint8Array(0));
    if (!r.ok || !r.out.length) refuse(reason(r.out));
    return { code: r.out, storage: r.store };
  }
  function call(code, storage, sender, fn, args) {
    const r = execute(code, storage, BigInt(sender), encode(fn, args));
    if (!r.ok) refuse(reason(r.out));
    return { out: r.out, storage: r.store };
  }
  return { keccak, toHex, fromHex, execute, encode, deploy, call, text, address };
})();
