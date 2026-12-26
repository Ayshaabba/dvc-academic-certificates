"""A small Ethereum Virtual Machine (EVM). It runs the bytecode of the compiled
Solidity contract, so every node can run the smart contract itself.

Left out on purpose: gas prices, ether and calls to other contracts. Instead of
gas there is a limit on the number of steps, so a contract always stops."""

M = 2**256
MAX_STEPS = 200000
MAX_MEMORY = 100000


class Refused(Exception):
    pass


# ---- Keccak-256, the hash function of Ethereum ---------------------------------
def _constants():
    out, r = [], 1
    for _ in range(24):
        c = 0
        for j in range(7):
            if r & 1:
                c |= 1 << (1 << j) - 1
            r = (r << 1) ^ (0x171 if r & 0x80 else 0)
        out.append(c)
    return out


RC, M64 = _constants(), 2**64 - 1


def _rot(x, n):
    n %= 64
    return (x << n | x >> 64 - n) & M64


def keccak(data):
    data = bytearray(data) + b"\x01"
    data += bytes(-len(data) % 136)
    data[-1] |= 0x80
    a = [0] * 25                    # lane x, y is a[x + 5 * y]
    for start in range(0, len(data), 136):
        for i in range(17):
            a[i] ^= int.from_bytes(data[start + 8 * i:start + 8 * i + 8], "little")
        for rc in RC:
            c = [a[x] ^ a[x + 5] ^ a[x + 10] ^ a[x + 15] ^ a[x + 20] for x in range(5)]
            a = [a[i] ^ c[(i + 4) % 5] ^ _rot(c[(i + 1) % 5], 1) for i in range(25)]
            x, y, lane = 1, 0, a[1]
            for t in range(24):
                x, y = y, (2 * x + 3 * y) % 5
                lane, a[x + 5 * y] = a[x + 5 * y], _rot(lane, (t + 1) * (t + 2) // 2)
            for y in range(0, 25, 5):
                row = a[y:y + 5]
                for x in range(5):
                    a[y + x] = row[x] ^ ~row[(x + 1) % 5] & M64 & row[(x + 2) % 5]
            a[0] ^= rc
    return b"".join(v.to_bytes(8, "little") for v in a[:4])


# ---- the machine -----------------------------------------------------------------
def _signed(x):
    return x - M if x >> 255 else x


def _div(a, b, mod=False):          # signed division rounds toward zero
    if b == 0:
        return 0
    q = abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1)
    return a - b * q if mod else q


TWO = {                             # operations with two inputs
    0x01: lambda a, b: a + b, 0x02: lambda a, b: a * b, 0x03: lambda a, b: a - b,
    0x04: lambda a, b: a // b if b else 0, 0x05: lambda a, b: _div(_signed(a), _signed(b)),
    0x06: lambda a, b: a % b if b else 0, 0x07: lambda a, b: _div(_signed(a), _signed(b), True),
    0x0A: lambda a, b: pow(a, b, M),
    0x10: lambda a, b: a < b, 0x11: lambda a, b: a > b,
    0x12: lambda a, b: _signed(a) < _signed(b), 0x13: lambda a, b: _signed(a) > _signed(b),
    0x14: lambda a, b: a == b, 0x16: lambda a, b: a & b, 0x17: lambda a, b: a | b, 0x18: lambda a, b: a ^ b,
    0x1A: lambda a, b: b >> 8 * (31 - a) & 255 if a < 32 else 0,
    0x1B: lambda a, b: b << a if a < 256 else 0, 0x1C: lambda a, b: b >> a if a < 256 else 0,
    0x1D: lambda a, b: _signed(b) >> min(a, 255)}


def execute(code, storage, caller, data):
    """Run bytecode. Returns (ok, output, new storage). If ok is False, nothing changes."""
    stack, mem, store, pc = [], bytearray(), dict(storage), 0
    jumps, i = set(), 0
    while i < len(code):            # valid jump targets (0x5B outside of PUSH data)
        if code[i] == 0x5B:
            jumps.add(i)
        i += code[i] - 0x5E if 0x60 <= code[i] <= 0x7F else 1

    def grow(at, size):
        if size and at + size > MAX_MEMORY:
            raise Refused("the contract uses too much memory")
        if size and at + size > len(mem):
            mem.extend(bytes(-(-(at + size) // 32) * 32 - len(mem)))

    def load(at, size):
        grow(at, size)
        return bytes(mem[at:at + size]) if size else b""

    def save(at, value):
        grow(at, len(value))
        if value:
            mem[at:at + len(value)] = value

    def part(source, at, size):     # bytes after the end count as zero
        if size > MAX_MEMORY:
            raise Refused("the contract uses too much memory")
        return source[at:at + size].ljust(size, b"\0")

    pop = stack.pop
    try:
        for _ in range(MAX_STEPS):
            op = code[pc] if pc < len(code) else 0
            pc += 1
            if 0x5F <= op <= 0x7F:                      # PUSH0 - PUSH32
                n = op - 0x5F
                stack.append(int.from_bytes(part(code, pc, n), "big"))
                pc += n
            elif 0x80 <= op <= 0x8F:                    # DUP
                stack.append(stack[-(op - 0x7F)] if len(stack) > op - 0x80 else [][0])
            elif 0x90 <= op <= 0x9F:                    # SWAP
                n = op - 0x8E
                stack[-1], stack[-n] = stack[-n], stack[-1]
            elif op in TWO:
                a, b = pop(), pop()
                stack.append(int(TWO[op](a, b)) % M)
            elif op == 0x00:                            # STOP
                return True, b"", store
            elif op in (0x08, 0x09):                    # ADDMOD, MULMOD
                a, b, n = pop(), pop(), pop()
                stack.append(((a + b if op == 8 else a * b) % n) if n else 0)
            elif op == 0x0B:                            # SIGNEXTEND
                k, x = pop(), pop()
                if k < 31:
                    bit = 8 * k + 7
                    x = x | M - (1 << bit) if x >> bit & 1 else x & (1 << bit) - 1
                stack.append(x)
            elif op == 0x15:                            # ISZERO
                stack.append(int(pop() == 0))
            elif op == 0x19:                            # NOT
                stack.append(M - 1 - pop())
            elif op == 0x20:                            # KECCAK256
                at, size = pop(), pop()
                stack.append(int.from_bytes(keccak(load(at, size)), "big"))
            elif op == 0x33:                            # CALLER (msg.sender)
                stack.append(caller)
            elif op == 0x34:                            # CALLVALUE (no ether here)
                stack.append(0)
            elif op == 0x35:                            # CALLDATALOAD
                stack.append(int.from_bytes(part(data, pop(), 32), "big"))
            elif op == 0x36:                            # CALLDATASIZE
                stack.append(len(data))
            elif op == 0x38:                            # CODESIZE
                stack.append(len(code))
            elif op in (0x37, 0x39):                    # CALLDATACOPY, CODECOPY
                to, at, size = pop(), pop(), pop()
                save(to, part(data if op == 0x37 else code, at, size))
            elif op == 0x50:                            # POP
                pop()
            elif op == 0x51:                            # MLOAD
                stack.append(int.from_bytes(load(pop(), 32), "big"))
            elif op == 0x52:                            # MSTORE
                at, value = pop(), pop()
                save(at, value.to_bytes(32, "big"))
            elif op == 0x53:                            # MSTORE8
                at, value = pop(), pop()
                save(at, bytes([value & 255]))
            elif op == 0x54:                            # SLOAD: read the blockchain storage
                stack.append(store.get(pop(), 0))
            elif op == 0x55:                            # SSTORE: write the blockchain storage
                key, value = pop(), pop()
                store[key] = value
            elif op in (0x56, 0x57):                    # JUMP, JUMPI
                to = pop()
                if op == 0x56 or pop():
                    if to not in jumps:
                        return False, b"", storage
                    pc = to
            elif op == 0x58:                            # PC
                stack.append(pc - 1)
            elif op == 0x59:                            # MSIZE
                stack.append(len(mem))
            elif op == 0x5B:                            # JUMPDEST
                pass
            elif 0xA0 <= op <= 0xA4:                    # LOG (events)
                at, size = pop(), pop()
                load(at, size)
                for _ in range(op - 0xA0):
                    pop()
            elif op in (0xF3, 0xFD):                    # RETURN, REVERT (a require failed)
                at, size = pop(), pop()
                out = load(at, size)
                return (True, out, store) if op == 0xF3 else (False, out, storage)
            else:                                       # INVALID or not supported
                return False, b"", storage
            if len(stack) > 1024:
                return False, b"", storage
    except IndexError:                                  # stack is empty
        return False, b"", storage
    raise Refused("the contract runs too long")


# ---- calling Solidity functions (ABI) -----------------------------------------------
def encode(signature, args):        # issue(string,string) + arguments -> call data
    if not isinstance(signature, str) or not signature.endswith(")") or "(" not in signature:
        raise Refused("wrong function")
    types = signature[signature.index("(") + 1:-1]
    types = types.split(",") if types else []
    if not isinstance(args, list) or len(args) != len(types):
        raise Refused("wrong number of arguments")
    head, tail = b"", b""
    for kind, value in zip(types, args):
        if not isinstance(value, str) or len(value) > 500:
            raise Refused("wrong argument")
        if kind == "address":
            if len(value) != 42 or value[:2] != "0x" or any(c not in "0123456789abcdef" for c in value[2:]):
                raise Refused("wrong address")
            head += bytes(12) + bytes.fromhex(value[2:])
        elif kind == "string":
            raw = value.encode()
            head += (32 * len(types) + len(tail)).to_bytes(32, "big")
            tail += len(raw).to_bytes(32, "big") + raw + bytes(-len(raw) % 32)
        else:
            raise Refused("wrong argument type")
    return keccak(signature.encode())[:4] + head + tail


def text(out):                      # one string from the output
    size = int.from_bytes(out[32:64], "big")
    return out[64:64 + size].decode("utf-8", "replace")


def reason(out):                    # the message of a failed require
    return text(out[4:]) if out[:4].hex() == "08c379a0" else "the contract stopped with an error"


def deploy(bytecode, sender):       # runs the constructor -> (contract code, storage)
    if not isinstance(bytecode, str) or len(bytecode) > 50000:
        raise Refused("wrong bytecode")
    try:
        code = bytes.fromhex(bytecode[2:])
    except ValueError:
        raise Refused("wrong bytecode")
    ok, out, store = execute(code, {}, int(sender, 16), b"")
    if not ok or not out:
        raise Refused(reason(out))
    return out, store


def call(code, storage, sender, function, args):    # -> (output, new storage)
    ok, out, store = execute(code, storage, int(sender, 16), encode(function, args))
    if not ok:
        raise Refused(reason(out))
    return out, store
