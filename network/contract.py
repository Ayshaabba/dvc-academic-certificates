"""Runs smart contracts that are stored on the blockchain.

The language is small on purpose. A contract can only check conditions
(require) and store text (set). It has no loops, files, clock or random
numbers, so it always stops and gives the same result on every node."""
import re

NAME = r"[A-Za-z_][A-Za-z0-9_]*"
VALUE = rf'(?:{NAME}\[{NAME}\]|{NAME}|"[^"]*")'
CONTRACT = re.compile(rf"contract ({NAME})")
FUNCTION = re.compile(rf"function ({NAME})\(((?:{NAME}(?:, *{NAME})*)?)\)")
REQUIRE = re.compile(rf'require (not )?({VALUE})(?: (==|!=) ({VALUE}))? else "([^"]*)"')
SET = re.compile(rf"set ({NAME}|{NAME}\[{NAME}\]) = ({VALUE})")


class Refused(Exception):
    pass


def parse(source):
    """Text -> (contract name, functions)."""
    if len(source) > 10000:
        raise Refused("contract is too long")
    name, functions, steps = "", {}, None
    for number, line in enumerate(source.split("\n"), 1):
        line = line.strip(" \t\r")
        if not line or line.startswith("#"):
            continue
        if m := CONTRACT.fullmatch(line):
            name = m[1]
        elif line == "on deploy":
            functions["on deploy"] = ([], steps := [])
        elif m := FUNCTION.fullmatch(line):
            args = [a.strip() for a in m[2].split(",")] if m[2] else []
            if m[1] in functions or "sender" in args or len(set(args)) != len(args):
                raise Refused(f"contract line {number}: name used twice")
            functions[m[1]] = (args, steps := [])
        elif steps is not None and (m := REQUIRE.fullmatch(line)):
            steps.append(("require", *m.groups()))
        elif steps is not None and (m := SET.fullmatch(line)):
            steps.append(("set", *m.groups()))
        else:
            raise Refused(f"contract line {number}: not understood")
    if not name:
        raise Refused("contract has no name")
    return name, functions


def run(source, state, function, sender, args):
    """Run one function and return the new state. Raises Refused if a rule fails,
    and then nothing is changed."""
    functions = parse(source)[1]
    if function not in functions:
        raise Refused(f"the contract has no function '{function}'")
    names, steps = functions[function]
    if set(args) != set(names) or not all(isinstance(v, str) and len(v) <= 500 for v in args.values()):
        raise Refused(f"{function} needs: {', '.join(names) or 'nothing'}")
    local, state = {**args, "sender": sender}, dict(state)

    def place(text):                # registered[sender] -> registered[did:dvc:...]
        if "[" in text:
            base, key = text[:-1].split("[")
            return f"{base}[{read(key)}]"
        return text

    def read(text):
        if text[0] == '"':
            return text[1:-1]
        return local[text] if text in local else state.get(place(text), "")

    for step in steps:
        if step[0] == "require":
            _, negate, left, op, right, message = step
            ok = read(left) != "" if not op else (read(left) == read(right)) == (op == "==")
            if ok == bool(negate):
                raise Refused(message)
        else:
            if step[1] in local:
                raise Refused(f"cannot change {step[1]}")
            state[place(step[1])] = read(step[2])
    return state
